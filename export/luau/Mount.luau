-- Baut eine UI aus App.luau (Daten) mit Instance.new und haelt sie aktuell, ohne React.
-- Teil des Luau-Exports von swissui-studio (Ausbaustufe 7). Wird unveraendert in jeden Export kopiert.
--
-- Prinzip: Jeder gebundene Wert (bind) nennt die Variablen, von denen er abhaengt (deps). Aendert sich
-- eine Variable, werden nur diese Werte neu berechnet und nur geaenderte Properties gesetzt.
-- Listen (rep) werden ueber den Schluessel (key) abgeglichen: bestehende Eintraege bleiben, neue kommen
-- dazu, entfernte werden zerstoert. Die Reihenfolge in Layouts haelt LayoutOrder = Listenindex.

local Runtime = require(script.Parent.Runtime)

local Mount = {}

type Scope = {
	I: { [string]: any },
	binds: { any },
	slots: { any },
	instances: { Instance },
}

local function newScope(parentI: { [string]: any }?): Scope
	local I = if parentI then setmetatable({}, { __index = parentI }) else {}
	return { I = I, binds = {}, slots = {}, instances = {} }
end

local function hits(deps: { string }, changed: { [string]: boolean }?): boolean
	if changed == nil then
		return true
	end
	for _, d in deps do
		if changed[d] then
			return true
		end
	end
	return false
end

local function split(text: string): { [string]: boolean }
	local out = {}
	for tag in string.gmatch(text or "", "%S+") do
		out[tag] = true
	end
	return out
end

local function setTags(instance: Instance, text: string, previous: string?)
	local new = split(text)
	for tag in split(previous or "") do
		if not new[tag] then
			instance:RemoveTag(tag)
		end
	end
	for tag in new do
		instance:AddTag(tag)
	end
end

function Mount.mount(App: any, target: Instance, styles: any, localization: LocalizationTable?)
	local S: { [string]: any } = {}
	local external: { [string]: boolean } = {}
	for _, v in App.vars do
		external[v.name] = v.external
		S[v.name] = v.default()
	end
	local byId: { [string]: Instance } = {}
	local roots: { Instance } = {}
	local root = newScope(nil)
	local refresh: (scope: Scope, changed: { [string]: boolean }?) -> ()

	local ctx: any = { state = S, props = { styles = styles, localization = localization }, set = {} }

	-- Ausbaustufe 12: Tasten-Hinweise folgen dem zuletzt benutzten Eingabegeraet
	local inputConn: RBXScriptConnection? = nil
	if App.usesInput then
		S.__input = Runtime.inputKind()
	end

	-- Ausbaustufe 11: abgeleitete Zaehler (countUp) laufen ihrer Variable nach
	local counts = App.countUps or {}
	local countTarget: { [string]: any } = {}
	local countCancel: { [string]: () -> () } = {}
	local setVar: (name: string, value: any) -> ()
	local function syncCounts(animate: boolean)
		for _, cu in counts do
			local target = S[cu.from]
			if countTarget[cu.name] ~= target then
				countTarget[cu.name] = target
				if countCancel[cu.name] then
					countCancel[cu.name]()
					countCancel[cu.name] = nil
				end
				local from = S[cu.name]
				if animate and type(from) == "number" and type(target) == "number" then
					countCancel[cu.name] = Runtime.countUp(from, target, cu.duration, function(value: number)
						setVar(cu.name, value)
					end)
				else
					S[cu.name] = target
				end
			end
		end
	end
	syncCounts(false)

	setVar = function(name: string, value: any)
		if type(value) == "function" then
			value = value(S[name])
		end
		if S[name] == value and type(value) ~= "table" then
			return
		end
		S[name] = value
		refresh(root, { [name] = true })
		syncCounts(true)
	end
	for _, v in App.vars do
		if not v.external then
			ctx.set[v.name] = function(value: any)
				setVar(v.name, value)
			end
		end
	end

	local function playAnimation(id: string, wait: boolean?)
		local animation = App.animations[id]
		if not animation then
			return
		end
		local tween = Runtime.animate(byId[animation.target], animation)
		local andThen = animation.andThen
		if andThen then
			if tween then
				tween.Completed:Once(function()
					playAnimation(andThen)
				end)
			else
				playAnimation(andThen)
			end
		end
		if wait and tween then
			tween.Completed:Wait()
		end
	end
	ctx.playAnimation = playAnimation

	local function apply(b: any, I: any)
		local ok, value = pcall(b.get, S, I)
		if not ok then
			warn("[SwissUI] Wert " .. b.prop .. " von " .. b.instance:GetFullName() .. ": " .. tostring(value))
			return
		end
		if b.done and b.last == value then
			return
		end
		local previous = b.last
		b.last, b.done = value, true
		if b.prop == "__tags" then
			setTags(b.instance, value, previous)
			return
		end
		local target: any = b.instance
		local okSet, err = pcall(function()
			target[b.prop] = value
		end)
		if not okSet then
			warn("[SwissUI] " .. b.instance:GetFullName() .. "." .. b.prop .. ": " .. tostring(err))
		end
	end

	local build: (spec: any, parent: Instance, scope: Scope, index: number?) -> Instance?
	local reconcile: (slot: any) -> ()

	build = function(spec, parent, scope, index)
		local ok, instance = pcall(Instance.new, spec.class)
		if not ok then
			warn("[SwissUI] Klasse " .. spec.class .. " nicht erzeugbar: " .. tostring(instance))
			return nil
		end
		instance.Name = spec.name
		local dyn: any = instance
		for k, v in spec.props or {} do
			local okP, err = pcall(function()
				dyn[k] = v
			end)
			if not okP then
				warn("[SwissUI] " .. spec.id .. "." .. k .. ": " .. tostring(err))
			end
		end
		if spec.order and index then
			dyn.LayoutOrder = index
		end
		if spec.tags then
			setTags(instance, spec.tags, nil)
		end
		if spec.localize and localization then
			dyn.RootLocalizationTable = localization
		end
		for prop, b in spec.bind or {} do
			local binding = { instance = instance, prop = prop, get = b.get, deps = b.deps, last = nil, done = false }
			table.insert(scope.binds, binding)
			apply(binding, scope.I)
		end
		for event, run in spec.events or {} do
			local I = scope.I
			dyn[event]:Connect(function()
				run(ctx, I)
			end)
		end
		if spec.link then
			local link = Instance.new("StyleLink")
			link.Name = "StyleLink"
			link.StyleSheet = styles.sheets[spec.link]
			link.Parent = instance
		end
		if spec.init then
			spec.init(instance, scope.I)
		end
		if not spec.rep then
			byId[spec.id] = instance
		end
		for _, child in spec.children or {} do
			if child.rep then
				local slot = { spec = child, parent = instance, scope = scope, entries = {}, order = {} }
				table.insert(scope.slots, slot)
				reconcile(slot)
			else
				build(child, instance, scope, nil)
			end
		end
		instance.Parent = parent
		table.insert(scope.instances, instance)
		return instance
	end

	-- Liste abgleichen: Eintraege per key behalten, neue bauen, entfernte zerstoeren
	reconcile = function(slot)
		local spec = slot.spec
		local list = spec.rep.list(S, slot.scope.I) or {}
		local seen = {}
		local order = {}
		for index, item in list do
			local key = if spec.rep.key and type(item) == "table" and item[spec.rep.key] ~= nil
				then item[spec.rep.key]
				else index
			local entry = slot.entries[key]
			if entry and not seen[key] then
				local changedItem = not rawequal(entry.scope.I[spec.rep.as], item) or entry.index ~= index
				entry.scope.I[spec.rep.as] = item
				entry.scope.I.__i = index
				if entry.index ~= index and spec.order and entry.instance then
					local dynEntry: any = entry.instance
					dynEntry.LayoutOrder = index
				end
				entry.index = index
				if changedItem then
					refresh(entry.scope, nil)
				end
			else
				local scope = newScope(slot.scope.I)
				scope.I[spec.rep.as] = item
				scope.I.__i = index
				local instance = build(spec, slot.parent, scope, index)
				entry = { scope = scope, instance = instance, index = index }
				slot.entries[key] = entry
			end
			seen[key] = true
			table.insert(order, key)
		end
		for key, entry in slot.entries do
			if not seen[key] then
				if entry.instance then
					entry.instance:Destroy()
				end
				slot.entries[key] = nil
			end
		end
		slot.order = order
	end

	refresh = function(scope, changed)
		for _, b in scope.binds do
			if hits(b.deps, changed) or changed == nil then
				apply(b, scope.I)
			end
		end
		for _, slot in scope.slots do
			if changed == nil or hits(slot.spec.rep.deps, changed) then
				reconcile(slot)
			end
			for _, entry in slot.entries do
				refresh(entry.scope, changed)
			end
		end
	end

	-- Dienst-Properties
	local services = {}
	local function applyServices(changed: { [string]: boolean }?)
		for i, s in App.services do
			if changed == nil or hits(s.deps, changed) then
				local okV, value = pcall(s.get, S, {})
				if okV then
					local svc = game:GetService(s.service)
					local changedSvc, previous = Runtime.setService(svc, s.property, value)
					if changedSvc and services[i] == nil then
						services[i] = { svc = svc, property = s.property, previous = previous }
					end
				end
			end
		end
	end

	local function setProps(props: { [string]: any })
		local changed = {}
		for k, v in props do
			if string.sub(k, 1, 2) == "on" then
				ctx.props[k] = v
			end
		end
		for k in ctx.props do
			if string.sub(k, 1, 2) == "on" and props[k] == nil then
				ctx.props[k] = nil
			end
		end
		for _, v in App.vars do
			if v.external then
				local value = props[v.name]
				if value == nil then
					value = v.default()
				end
				if S[v.name] ~= value or type(value) == "table" then
					S[v.name] = value
					changed[v.name] = true
				end
			end
		end
		return changed
	end

	local handle = {}
	local mounted = false
	function handle.set(props: { [string]: any })
		local changed = setProps(props)
		if not mounted then
			mounted = true
			syncCounts(false)
			for _, spec in App.screens do
				local instance = build(spec, target, root, nil)
				if instance then
					table.insert(roots, instance)
				end
			end
			for _, spec in App.screens do
				local function refs(s: any)
					for prop, id in s.refs or {} do
						local a, b = byId[s.id], byId[id]
						if a and b then
							local dynA: any = a
							dynA[prop] = b
						end
					end
					for _, child in s.children or {} do
						refs(child)
					end
				end
				refs(spec)
			end
			applyServices(nil)
			if App.usesInput then
				inputConn = Runtime.onInputKind(function(kind: string)
					setVar("__input", kind)
				end)
			end
			for _, id in App.mountAnimations do
				playAnimation(id)
			end
			return
		end
		if next(changed) then
			refresh(root, changed)
			applyServices(changed)
			syncCounts(true)
		end
	end
	function handle.unmount()
		if inputConn then
			inputConn:Disconnect()
			inputConn = nil
		end
		for _, cancel in countCancel do
			cancel()
		end
		table.clear(countCancel)
		for _, id in App.unmountAnimations do
			playAnimation(id)
		end
		for _, s in services do
			Runtime.setService(s.svc, s.property, s.previous)
		end
		for _, instance in roots do
			instance:Destroy()
		end
		table.clear(roots)
	end
	-- Nur fuer Tests: aktueller Zustand und Instanzen nach id
	handle.state = S
	handle.byId = byId
	return handle
end

return Mount
