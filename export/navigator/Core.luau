-- Navigator fuer mehrere UIs eines Spiels (Ausbaustufe 10). Teil von swissui-studio, wird unveraendert
-- nach <exportDir>/_Navigator/Core.luau kopiert; _Navigator/init.luau (aus ui.flow.json erzeugt) ruft Core.new.
--
-- Arten: hud (immer sichtbar), page (hoechstens eine zugleich), modal (liegt darueber, sperrt Eingaben
-- darunter), toast (kurze Meldung, schliesst nach duration). Eine UI wird erst beim ersten Oeffnen
-- eingehaengt. Signale aus ui.flow.json oeffnen und schliessen UIs; das Spiel schreibt dafuer keinen Code.
-- Zurueck (Gamepad B, Escape, Backspace) schliesst die oberste page oder modal.

local Core = {}
Core.version = "1.0.0"

export type UiSpec = {
	kind: string,
	module: () -> any,
	keep: boolean?,
	duration: number?,
	initialSelection: string?,
}
export type Transition = { from: string, signal: string, action: string, to: string? }
export type Flow = {
	uis: { [string]: UiSpec },
	transitions: { Transition },
	toasts: { max: number?, duration: number?, colors: { [string]: string }? }?,
	backKeys: { string }?,
	displayOrder: { [string]: number }?,
}

local DEFAULT_ORDER = { hud = 0, page = 10, modal = 100, toast = 1000 }
local DEFAULT_COLORS = { info = "#2B2F3A", success = "#1F7A4D", error = "#A12D2D" }

function Core.new(flow: Flow)
	local nav = {}
	local services = {
		ContextActionService = game:GetService("ContextActionService"),
		TweenService = game:GetService("TweenService"),
		GuiService = game:GetService("GuiService"),
	}
	local order = flow.displayOrder or DEFAULT_ORDER
	local parent: Instance? = nil
	local gameProps: { [string]: { [string]: any } } = {}
	local mounted: { [string]: { handle: any, folder: Folder, visible: boolean } } = {}
	local stack: { string } = {} -- offene page/modal, oberste zuletzt
	local blocker: ScreenGui? = nil
	local backBound = false
	local listeners: { (event: string, name: string) -> () } = {}
	local previousSelection: { [string]: GuiObject? } = {}
	local restoreSelection: (name: string) -> ()

	local function usingGamepad(): boolean
		local ok, last = pcall(function()
			return game:GetService("UserInputService"):GetLastInputType()
		end)
		return ok and last ~= nil and string.sub(last.Name, 1, 7) == "Gamepad"
	end

	local function emit(event: string, name: string)
		for _, fn in listeners do
			task.spawn(fn, event, name)
		end
	end

	local function guisOf(name: string): { ScreenGui }
		local m = mounted[name]
		local out = {}
		if m then
			for _, child in m.folder:GetChildren() do
				if child:IsA("ScreenGui") then
					table.insert(out, child)
				end
			end
		end
		return out
	end

	-- DisplayOrder zentral je Art; Modals stapeln sich ueber ihrer Position im Stapel
	local function orderOf(name: string): number
		local kind = flow.uis[name].kind
		local base = order[kind] or 0
		if kind == "modal" then
			local pos = table.find(stack, name) or #stack
			base += pos * 2
		end
		return base
	end
	local function applyOrder(name: string, gui: ScreenGui)
		local own = gui:GetAttribute("rui_baseDisplayOrder")
		if own == nil then
			own = gui.DisplayOrder
			gui:SetAttribute("rui_baseDisplayOrder", own)
		end
		gui.DisplayOrder = orderOf(name) + (own :: number)
	end

	local function topModal(): string?
		for i = #stack, 1, -1 do
			if flow.uis[stack[i]].kind == "modal" then
				return stack[i]
			end
		end
		return nil
	end

	-- Sperre unter dem obersten Modal: unsichtbarer Knopf ueber den ganzen Bildschirm schluckt Klicks
	local function updateBlocker()
		local modal = topModal()
		if not modal then
			if blocker then
				blocker.Enabled = false
			end
			return
		end
		if not blocker then
			local gui = Instance.new("ScreenGui")
			gui.Name = "RUI_ModalBlocker"
			gui.IgnoreGuiInset = true
			gui.ResetOnSpawn = false
			gui.ZIndexBehavior = Enum.ZIndexBehavior.Sibling
			local button = Instance.new("TextButton")
			button.Name = "Blocker"
			button.Text = ""
			button.AutoButtonColor = false
			button.BackgroundTransparency = 1
			button.Size = UDim2.fromScale(1, 1)
			button.Active = true
			button.Selectable = false
			button.Parent = gui
			gui.Parent = parent
			blocker = gui
		end
		local b = blocker :: ScreenGui
		b.DisplayOrder = orderOf(modal) - 1
		b.Enabled = true
	end

	local function setVisible(name: string, visible: boolean)
		for _, gui in guisOf(name) do
			gui.Enabled = visible
		end
		mounted[name].visible = visible
	end

	local updateBack: () -> ()
	local runTransition: (t: Transition, payload: any) -> ()

	-- Props fuer eine UI: Werte des Spiels plus on<Signal> fuer jeden Uebergang (ruft danach den Callback des Spiels)
	local function propsFor(name: string, extra: { [string]: any }?): { [string]: any }
		local props = table.clone(gameProps[name] or {})
		for k, v in extra or {} do
			props[k] = v
		end
		for _, t in flow.transitions do
			if t.from == name then
				local key = "on" .. t.signal
				local original = props[key]
				props[key] = function(payload: any)
					runTransition(t, payload)
					if original then
						original(payload)
					end
				end
			end
		end
		return props
	end

	local function mount(name: string, extra: { [string]: any }?)
		local spec = flow.uis[name]
		assert(spec, "[Navigator] UI unbekannt: " .. tostring(name))
		assert(parent, "[Navigator] zuerst start(playerGui) aufrufen")
		local folder = Instance.new("Folder")
		folder.Name = "RUI_" .. name
		folder.Parent = parent
		folder.ChildAdded:Connect(function(child)
			if child:IsA("ScreenGui") then
				applyOrder(name, child)
			end
		end)
		local module = spec.module()
		local handle = module.mount(folder, propsFor(name, extra))
		mounted[name] = { handle = handle, folder = folder, visible = true }
		for _, gui in guisOf(name) do
			applyOrder(name, gui)
		end
		emit("open", name)
	end

	local function hide(name: string)
		local m = mounted[name]
		if not m then
			return
		end
		if previousSelection[name] ~= nil or flow.uis[name].kind == "page" or flow.uis[name].kind == "modal" then
			restoreSelection(name)
		end
		local spec = flow.uis[name]
		if spec.keep then
			setVisible(name, false)
		else
			m.handle.unmount()
			m.folder:Destroy()
			mounted[name] = nil
		end
		emit("close", name)
	end

	local function show(name: string, extra: { [string]: any }?)
		local m = mounted[name]
		if m then
			if extra then
				m.handle.patch(extra)
			end
			setVisible(name, true)
			for _, gui in guisOf(name) do
				applyOrder(name, gui)
			end
			emit("open", name)
		else
			mount(name, extra)
		end
		local spec = flow.uis[name]
		if spec.kind == "page" or spec.kind == "modal" then
			-- Stufe 12: Startauswahl fuer Gamepad (gamepad.start im Dokument = Tag RUI_SelectStart,
			-- oder initialSelection aus ui.flow.json); vorige Auswahl merken
			previousSelection[name] = services.GuiService.SelectedObject
			task.defer(function()
				local m2 = mounted[name]
				if not m2 or not usingGamepad() then
					return
				end
				for _, d in m2.folder:GetDescendants() do
					if d:IsA("GuiObject") and (if spec.initialSelection
						then d:GetAttribute("rui_id") == spec.initialSelection or d.Name == spec.initialSelection
						else d:HasTag("RUI_SelectStart")) then
						services.GuiService.SelectedObject = d
						break
					end
				end
			end)
		end
	end

	-- Stufe 12: beim Schliessen die vorige Auswahl wiederherstellen (falls es sie noch gibt)
	restoreSelection = function(name: string)
		local prev = previousSelection[name]
		previousSelection[name] = nil
		local current = services.GuiService.SelectedObject
		local m = mounted[name]
		local inside = current == nil or (m ~= nil and current:IsDescendantOf(m.folder)) or current.Parent == nil
		if inside then
			services.GuiService.SelectedObject = if prev and prev.Parent then prev else nil
		end
	end

	local function removeFromStack(name: string)
		local i = table.find(stack, name)
		if i then
			table.remove(stack, i)
		end
	end

	-- Oeffnet eine UI. page: schliesst die offene page (und Modals darueber). modal: oben auf den Stapel.
	function nav.open(name: string, props: { [string]: any }?)
		local spec = flow.uis[name]
		assert(spec, "[Navigator] UI unbekannt: " .. tostring(name))
		if spec.kind == "page" then
			for i = #stack, 1, -1 do
				if stack[i] ~= name then
					hide(stack[i])
				end
			end
			table.clear(stack)
			table.insert(stack, name)
		elseif spec.kind == "modal" then
			removeFromStack(name)
			table.insert(stack, name)
		end
		show(name, props)
		if spec.kind == "toast" then
			local duration = spec.duration or (flow.toasts and flow.toasts.duration) or 3
			task.delay(duration, function()
				hide(name)
			end)
		end
		updateBlocker()
		updateBack()
	end

	-- Schliesst eine UI (ohne Namen: die oberste page/modal).
	function nav.close(name: string?)
		local target = name or stack[#stack]
		if not target then
			return
		end
		removeFromStack(target)
		hide(target)
		updateBlocker()
		updateBack()
	end

	function nav.back(): boolean
		if #stack == 0 then
			return false
		end
		nav.close(stack[#stack])
		return true
	end

	-- Ersetzt die oberste UI durch eine andere (gleiche Art wie open).
	function nav.replace(name: string, props: { [string]: any }?)
		local top = stack[#stack]
		if top then
			removeFromStack(top)
			hide(top)
		end
		nav.open(name, props)
	end

	function nav.isOpen(name: string): boolean
		local m = mounted[name]
		return m ~= nil and m.visible
	end

	function nav.stack(): { string }
		return table.clone(stack)
	end

	function nav.handle(name: string): any
		local m = mounted[name]
		return m and m.handle
	end

	-- Werte und Callbacks des Spiels fuer eine UI (gilt beim naechsten Oeffnen, offene UIs sofort per patch)
	function nav.setProps(name: string, props: { [string]: any })
		gameProps[name] = table.clone(props)
		local m = mounted[name]
		if m then
			m.handle.update(propsFor(name, nil))
		end
	end

	function nav.onChange(fn: (event: string, name: string) -> ())
		table.insert(listeners, fn)
	end

	runTransition = function(t: Transition, _payload: any)
		if t.action == "open" then
			nav.open(t.to :: string)
		elseif t.action == "replace" then
			nav.replace(t.to :: string)
		elseif t.action == "close" then
			nav.close(t.from)
		elseif t.action == "back" then
			nav.back()
		end
	end

	-- Zurueck-Tasten nur gebunden, solange etwas offen ist (sonst gehoeren sie dem Spiel)
	updateBack = function()
		local cas = services.ContextActionService
		if #stack > 0 and not backBound then
			local keys = {}
			for _, k in flow.backKeys or { "ButtonB", "Escape", "Backspace" } do
				local code = (Enum.KeyCode :: any)[k]
				if code then
					table.insert(keys, code)
				end
			end
			cas:BindActionAtPriority("RUI_NavigatorBack", function(_, state)
				if state == Enum.UserInputState.Begin then
					nav.back()
					return Enum.ContextActionResult.Sink
				end
				return Enum.ContextActionResult.Pass
			end, false, 2000, table.unpack(keys))
			backBound = true
		elseif #stack == 0 and backBound then
			cas:UnbindAction("RUI_NavigatorBack")
			backBound = false
		end
	end

	-- ------------------------------------------------------------ Toasts
	local toastGui: ScreenGui? = nil
	local toastList: Frame? = nil
	local queue: { { text: string, kind: string, duration: number } } = {}
	local visibleToasts = 0
	local toastCount = 0

	local function ensureToastGui()
		if toastGui then
			return
		end
		local gui = Instance.new("ScreenGui")
		gui.Name = "RUI_Toasts"
		gui.ResetOnSpawn = false
		gui.DisplayOrder = order.toast or 1000
		local list = Instance.new("Frame")
		list.Name = "List"
		list.AnchorPoint = Vector2.new(0.5, 1)
		list.Position = UDim2.new(0.5, 0, 1, -24)
		list.Size = UDim2.new(0, 360, 1, -48)
		list.BackgroundTransparency = 1
		local layout = Instance.new("UIListLayout")
		layout.SortOrder = Enum.SortOrder.LayoutOrder
		layout.VerticalAlignment = Enum.VerticalAlignment.Bottom
		layout.HorizontalAlignment = Enum.HorizontalAlignment.Center
		layout.Padding = UDim.new(0, 8)
		layout.Parent = list
		list.Parent = gui
		gui.Parent = parent
		toastGui, toastList = gui, list
	end

	local showNext: () -> ()

	local function showToast(entry: { text: string, kind: string, duration: number })
		ensureToastGui()
		visibleToasts += 1
		toastCount += 1
		local colors = (flow.toasts and flow.toasts.colors) or {}
		local frame = Instance.new("Frame")
		frame.Name = "Toast" .. toastCount
		frame.LayoutOrder = toastCount
		frame.Size = UDim2.new(1, 0, 0, 44)
		frame.BackgroundColor3 = Color3.fromHex(colors[entry.kind] or DEFAULT_COLORS[entry.kind] or DEFAULT_COLORS.info)
		frame:SetAttribute("rui_toast", entry.kind)
		local corner = Instance.new("UICorner")
		corner.CornerRadius = UDim.new(0, 10)
		corner.Parent = frame
		local label = Instance.new("TextLabel")
		label.Name = "Text"
		label.BackgroundTransparency = 1
		label.Size = UDim2.new(1, -24, 1, 0)
		label.Position = UDim2.new(0, 12, 0, 0)
		label.Text = entry.text
		label.TextColor3 = Color3.fromHex("#FFFFFF")
		label.TextSize = 18
		label.TextWrapped = true
		label.FontFace = Font.new("rbxasset://fonts/families/GothamSSm.json", Enum.FontWeight.Medium)
		label.Parent = frame
		frame.Parent = toastList
		task.delay(entry.duration, function()
			local info = TweenInfo.new(0.2)
			local tween = services.TweenService:Create(frame, info, { BackgroundTransparency = 1 })
			services.TweenService:Create(label, info, { TextTransparency = 1 }):Play()
			tween.Completed:Once(function()
				frame:Destroy()
				visibleToasts -= 1
				showNext()
			end)
			tween:Play()
		end)
	end

	showNext = function()
		local max = (flow.toasts and flow.toasts.max) or 3
		while visibleToasts < max and #queue > 0 do
			showToast(table.remove(queue, 1) :: any)
		end
	end

	-- Kurze Meldung: kind = "info" | "success" | "error". Mehr als max warten in der Reihenfolge des Aufrufs.
	function nav.toast(text: string, kind: string?, duration: number?)
		table.insert(queue, {
			text = text,
			kind = kind or "info",
			duration = duration or (flow.toasts and flow.toasts.duration) or 3,
		})
		showNext()
	end

	-- ------------------------------------------------------------ Start
	-- Haengt die hud-UIs ein. props = { [UI-Name] = Werte und Callbacks des Spiels }.
	function nav.start(playerGui: Instance, props: { [string]: { [string]: any } }?)
		parent = playerGui
		for name, p in props or {} do
			gameProps[name] = table.clone(p)
		end
		local names = {}
		for name, spec in flow.uis do
			if spec.kind == "hud" then
				table.insert(names, name)
			end
		end
		table.sort(names)
		for _, name in names do
			show(name, nil)
		end
	end

	-- Alles aushaengen (z. B. beim Verlassen).
	function nav.stop()
		for name in mounted do
			local m = mounted[name]
			m.handle.unmount()
			m.folder:Destroy()
		end
		table.clear(mounted)
		table.clear(stack)
		if blocker then
			blocker:Destroy()
			blocker = nil
		end
		if toastGui then
			toastGui:Destroy()
			toastGui = nil
		end
		updateBack()
	end

	return nav
end

return Core
