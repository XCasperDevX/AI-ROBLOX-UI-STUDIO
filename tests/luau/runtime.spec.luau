--!nocheck
-- Luau-Tests der Runtime (export/react-luau/runtime/Runtime.luau), laufen mit Lune ohne Roblox:
--   lune run tests/luau/runtime.spec.luau
-- Roblox-Globals (game, Instance, Content) sind hier kleine Attrappen, die aufzeichnen, was die Runtime tut.
local fs = require("@lune/fs")
local luau = require("@lune/luau")
local process = require("@lune/process")

-- ------------------------------------------------------------ Attrappen
local services = {
	GuiService = { ReducedMotionEnabled = false },
	TweenService = {
		created = {},
		Create = function(self, instance, info, goal)
			local tween = { instance = instance, info = info, goal = goal, played = false }
			function tween:Play()
				self.played = true
			end
			table.insert(self.created, tween)
			return tween
		end,
	},
}
services.SoundService = {
	children = {},
	played = {},
	PlayLocalSound = function(self, sound)
		table.insert(self.played, sound)
	end,
}
local heartbeat = {}
services.RunService = {
	Heartbeat = {
		Connect = function(_, fn)
			local conn = { fn = fn, alive = true }
			function conn:Disconnect()
				self.alive = false
			end
			table.insert(heartbeat, conn)
			return conn
		end,
	},
}
local inputListeners = {}
services.UserInputService = {
	last = "Keyboard", GamepadEnabled = false, KeyboardEnabled = true, TouchEnabled = false,
	GetLastInputType = function(self) return { Name = self.last } end,
	GetImageForKeyCode = function(_, code) return "rbxasset://glyph/" .. tostring(code) end,
	GetStringForKeyCode = function(_, code) return "" end,
	LastInputTypeChanged = { Connect = function(_, fn)
		table.insert(inputListeners, fn)
		return { Disconnect = function() table.remove(inputListeners, table.find(inputListeners, fn)) end }
	end },
}
local function step(dt)
	for _, c in heartbeat do
		if c.alive then
			c.fn(dt)
		end
	end
end
local game = {
	GetService = function(_, name)
		return assert(services[name], "Dienst fehlt: " .. name)
	end,
}

local function newInstance(className)
	local inst = { ClassName = className, Name = className, children = {}, calls = {} }
	local parent = nil
	local mt = {}
	function mt.__index(t, k)
		if k == "Parent" then
			return parent
		end
		if k == "SetProperties" or k == "SetPropertyTransition" or k == "SetDefaultPropertyTransition" then
			return function(self, ...)
				table.insert(self.calls, { k, ... })
			end
		end
		if k == "IsA" then
			return function(self, c)
				return self.ClassName == c
			end
		end
		if k == "GetDescendants" then
			return function(self)
				local out = {}
				local function walk(i)
					for _, c in i.children do
						table.insert(out, c)
						walk(c)
					end
				end
				walk(self)
				return out
			end
		end
		return nil
	end
	function mt.__newindex(t, k, v)
		if k == "Parent" then
			parent = v
			if v then
				table.insert(v.children, t)
			end
		else
			rawset(t, k, v)
		end
	end
	return setmetatable(inst, mt)
end

local Content = {
	none = "<none>",
	fromUri = function(uri)
		return "<content " .. uri .. ">"
	end,
}

local function loadRuntime()
	local source = fs.readFile("export/react-luau/runtime/Runtime.luau")
	local KeyCode = setmetatable({}, { __index = function(_, k) return "KeyCode." .. k end })
	local env = setmetatable({ game = game, Instance = { new = newInstance }, Content = Content, Enum = { KeyCode = KeyCode } }, { __index = _G })
	local chunk = luau.load(source, { debugName = "Runtime", environment = env })
	return chunk()
end

-- ------------------------------------------------------------ Mini-Testrahmen
local failures, count = 0, 0
local function test(name, fn)
	count += 1
	local ok, err = pcall(fn)
	if ok then
		print("ok   " .. name)
	else
		failures += 1
		print("FAIL " .. name .. ": " .. tostring(err))
	end
end
local function eq(a, b, msg)
	if a ~= b then
		error(string.format("%s: erwartet %s, bekommen %s", msg or "Wert", tostring(b), tostring(a)), 2)
	end
end

local Runtime = loadRuntime()

-- ------------------------------------------------------------ Tests
test("version ist SemVer und passt zu wally.toml", function()
	assert(string.match(Runtime.version, "^%d+%.%d+%.%d+$"), Runtime.version)
	local wally = fs.readFile("export/react-luau/runtime/wally.toml")
	assert(string.find(wally, 'version = "' .. Runtime.version .. '"', 1, true), "wally.toml hat eine andere Version")
end)

test("check: gleiche Hauptversion und aelter/gleich ok", function()
	local major, minor = string.match(Runtime.version, "^(%d+)%.(%d+)")
	Runtime.check(Runtime.version, "ShopUI")
	Runtime.check(major .. ".0.0", "ShopUI")
end)

test("check: neuere Minor oder andere Hauptversion -> klare Fehlermeldung", function()
	local major = tonumber(string.match(Runtime.version, "^(%d+)"))
	for _, need in { string.format("%d.99.0", major), string.format("%d.0.0", major + 1) } do
		local ok, err = pcall(Runtime.check, need, "ShopUI")
		assert(not ok, "kein Fehler fuer " .. need)
		assert(string.find(tostring(err), "ShopUI", 1, true), "UI-Name fehlt")
		assert(string.find(tostring(err), need, 1, true), "verlangte Version fehlt")
		assert(string.find(tostring(err), Runtime.version, 1, true), "geladene Version fehlt")
	end
end)

test("format: alle {value}, keine Muster-Sonderzeichen", function()
	eq(Runtime.format("{value} / {value} Muenzen", 5), "5 / 5 Muenzen")
	eq(Runtime.format("100%% {value}", "a%b"), "100%% a%b")
	eq(Runtime.format("ohne", 1), "ohne")
end)

test("content: leer -> Content.none", function()
	eq(Runtime.content(nil), Content.none)
	eq(Runtime.content(""), Content.none)
	eq(Runtime.content("rbxassetid://1"), "<content rbxassetid://1>")
end)

test("tags: Listen flach, leere und nil fallen weg", function()
	eq(Runtime.tags({ "A", { "B", "" }, nil, "C", 5 }), "A B C")
	eq(Runtime.tags({}), "")
end)

test("children: Reihenfolge der Abschnitte bleibt", function()
	local out = Runtime.children({ "a", "b" }, {}, { "c" })
	eq(#out, 3)
	eq(table.concat(out, ","), "a,b,c")
end)

test("list: Reihenfolge und Index", function()
	local out = Runtime.list({ "x", "y" }, function(item, i)
		return item .. i
	end)
	eq(table.concat(out, ","), "x1,y2")
	eq(#Runtime.list(nil, function() end), 0)
end)

test("rule: Selector, Priority nur wenn ~= 0, Properties und Transitions", function()
	local sheet = newInstance("StyleSheet")
	local r = Runtime.rule(sheet, "rule-a", ".Panel", 0, { BackgroundTransparency = 1 })
	eq(r.ClassName, "StyleRule")
	eq(r.Selector, ".Panel")
	eq(rawget(r, "Priority"), nil, "Priority 0 nicht gesetzt")
	eq(r.calls[1][1], "SetProperties")
	eq(r.Parent, sheet)
	local r2 = Runtime.rule(sheet, "rule-b", ".X", 10, {}, { Size = "info" }, "default")
	eq(r2.Priority, 10)
	eq(r2.calls[2][1], "SetPropertyTransition")
	eq(r2.calls[3][1], "SetDefaultPropertyTransition")
	eq(#sheet.children, 2)
end)

test("derive: StyleDerive mit Quelle und Prioritaet", function()
	local sheet, source = newInstance("StyleSheet"), newInstance("StyleSheet")
	local d = Runtime.derive(sheet, "Derive1", source, nil)
	eq(d.ClassName, "StyleDerive")
	eq(d.StyleSheet, source)
	eq(d.Parent, sheet)
	eq(rawget(d, "Priority"), nil)
	eq(Runtime.derive(sheet, "Derive2", source, 3).Priority, 3)
end)

test("selectorErrors: sortiert, nur fehlerhafte Regeln", function()
	local sheet = newInstance("StyleSheet")
	local a = Runtime.rule(sheet, "b", ".B", 0, {})
	a.SelectorError = "kaputt"
	local b = Runtime.rule(sheet, "a", ".A", 0, {})
	b.SelectorError = ""
	local errs = Runtime.selectorErrors(sheet)
	eq(#errs, 1)
	eq(errs[1], "b (.B): kaputt")
end)

test("setService: alter Wert zurueck, gesperrte Property -> false", function()
	local svc = { TouchControlsEnabled = true }
	local ok, prev = Runtime.setService(svc, "TouchControlsEnabled", false)
	assert(ok and prev == true and svc.TouchControlsEnabled == false)
	local locked = setmetatable({}, { __index = function() return 1 end, __newindex = function() error("gesperrt") end })
	eq((Runtime.setService(locked, "X", 2)), false)
end)

test("animate: ReducedMotion skip / instant / keep", function()
	local inst = {}
	local anim = { target = "x", tween = "info", from = { A = 0 }, to = { A = 1 }, reducedMotion = "skip" }
	services.TweenService.created = {}
	services.GuiService.ReducedMotionEnabled = true
	eq(Runtime.animate(inst, anim), nil)
	eq(inst.A, nil, "skip setzt nichts")
	anim.reducedMotion = "instant"
	eq(Runtime.animate(inst, anim), nil)
	eq(inst.A, 1, "instant setzt Ziel")
	anim.reducedMotion = "keep"
	local tw = Runtime.animate(inst, anim)
	assert(tw and tw.played and tw.goal.A == 1)
	services.GuiService.ReducedMotionEnabled = false
	anim.reducedMotion = "skip"
	assert(Runtime.animate(inst, anim).played, "ohne ReducedMotion wird animiert")
	eq(Runtime.animate(nil, anim), nil)
end)

test("virtualWindow: Raster mit 1000 Eintraegen, Fenster bleibt gleich gross", function()
	local g = { count = 1000, columns = 4, stride = 110, gap = 10, viewport = 440, scroll = 0, padTop = 8, padBottom = 8 }
	local w = Runtime.virtualWindow(g, 2)
	eq(w.first, 1)
	eq(w.offset, 0)
	eq(w.canvas, 8 + 8 + 250 * 110 - 10)
	assert(w.last - w.first + 1 <= 4 * 7, "oben: sichtbare Zeilen plus Rand unten")
	g.scroll = 5000
	local w2 = Runtime.virtualWindow(g, 2)
	local size = w2.last - w2.first + 1
	eq((w2.first - 1) % 4, 0, "Fenster beginnt am Zeilenanfang")
	eq(w2.offset, (w2.first - 1) / 4 * 110)
	g.scroll = 20000
	local w4 = Runtime.virtualWindow(g, 2)
	eq(w4.last - w4.first + 1, size, "gleich viele Eintraege, egal wie weit gescrollt")
	assert(size <= 4 * 9, "hoechstens sichtbare Zeilen plus 2x2 Rand")
	g.scroll = 10 ^ 9
	local w3 = Runtime.virtualWindow(g, 2)
	eq(w3.last, 1000)
end)

test("virtualWindow: leer, ungemessen, Liste (1 Spalte)", function()
	local empty = Runtime.virtualWindow({ count = 0, columns = 3, stride = 50, gap = 0, viewport = 100, scroll = 0, padTop = 0, padBottom = 0 })
	eq(empty.last, 0)
	local unmeasured = Runtime.virtualWindow({ count = 100, columns = 3, stride = 0, gap = 0, viewport = 100, scroll = 0, padTop = 0, padBottom = 0 }, 1)
	eq(unmeasured.first, 1)
	eq(unmeasured.last, 6)
	local list = Runtime.virtualWindow({ count = 50, columns = 1, stride = 40, gap = 0, viewport = 200, scroll = 400, padTop = 0, padBottom = 0 }, 0)
	eq(list.first, 11)
	eq(list.last, 16)
	eq(list.offset, 400)
end)

test("range: nur Fenster, Index = Listenindex", function()
	local seen = {}
	local out = Runtime.range({ "a", "b", "c", "d" }, { first = 2, last = 9, offset = 0, canvas = 0 }, function(item, i)
		table.insert(seen, item .. i)
		return item
	end)
	eq(#out, 3)
	eq(table.concat(seen, ","), "b2,c3,d4")
end)

test("countRender zaehlt pro Knoten", function()
	Runtime.countRender("card")
	Runtime.countRender("card")
	eq(Runtime.renders.card, 2)
end)

test("countStep: ganze Zahlen bleiben ganz, Ende genau", function()
	eq(Runtime.countStep(0, 100, 0), 0)
	eq(Runtime.countStep(0, 100, 1), 100)
	local mid = Runtime.countStep(0, 100, 0.5)
	eq(mid % 1, 0)
	assert(mid > 50 and mid < 100, "Cubic Out ist in der Mitte schon weit: " .. mid)
	eq(Runtime.countStep(100, 0, 0.5) % 1, 0)
	eq(Runtime.countStep(0, 1.5, 2), 1.5)
end)

test("countUp: laeuft pro Bild, endet beim Ziel, Abbruch stoppt", function()
	local seen = {}
	Runtime.countUp(10, 20, 0.5, function(v)
		table.insert(seen, v)
	end)
	for _ = 1, 10 do
		step(0.1)
	end
	eq(seen[#seen], 20)
	eq(#seen, 5)
	local last
	local cancel = Runtime.countUp(0, 1000, 1, function(v)
		last = v
	end)
	step(0.1)
	cancel()
	local stopped = last
	step(0.5)
	eq(last, stopped)
end)

test("countUp: reduzierte Bewegung = sofort", function()
	services.GuiService.ReducedMotionEnabled = true
	local seen = {}
	Runtime.countUp(0, 50, 1, function(v)
		table.insert(seen, v)
	end)
	services.GuiService.ReducedMotionEnabled = false
	eq(#seen, 1)
	eq(seen[1], 50)
end)

test("playSound: ein Sound pro URI, leere URI tut nichts", function()
	Runtime.playSound("rbxassetid://1", 0.3)
	Runtime.playSound("rbxassetid://1")
	Runtime.playSound("")
	eq(#services.SoundService.played, 2)
	eq(services.SoundService.played[1], services.SoundService.played[2])
	eq(services.SoundService.played[1].SoundId, "rbxassetid://1")
	eq(services.SoundService.played[2].Volume, 0.5)
end)

test("haptic: ohne HapticService kein Fehler", function()
	Runtime.haptic("heavy", 0.1)
end)

test("inputKind und onInputKind: Wechsel Tastatur -> Gamepad -> Touch", function()
	local uis = services.UserInputService
	uis.last = "MouseMovement"
	eq(Runtime.inputKind(), "keyboard")
	local seen = {}
	local conn = Runtime.onInputKind(function(k) table.insert(seen, k) end)
	for _, name in { "Gamepad1", "Gamepad1", "Touch", "Focus" } do
		for _, fn in inputListeners do
			fn({ Name = name })
		end
	end
	conn:Disconnect()
	eq(table.concat(seen, ","), "gamepad,touch")
	uis.last = "None"
	uis.GamepadEnabled, uis.KeyboardEnabled = true, false
	eq(Runtime.inputKind(), "gamepad")
	uis.GamepadEnabled, uis.KeyboardEnabled, uis.last = false, true, "Keyboard"
end)

test("keyHint: Bild nur fuer Gamepad, Text nur fuer Tastatur, sichtbar je Geraet", function()
	local h = { gamepad = "ButtonX", keyboard = "E" }
	eq(Runtime.keyHint("gamepad", h, "image"), "rbxasset://glyph/KeyCode.ButtonX")
	eq(Runtime.keyHint("keyboard", h, "image"), "")
	eq(Runtime.keyHint("keyboard", h, "text"), "E")
	eq(Runtime.keyHint("gamepad", h, "text"), "")
	eq(Runtime.keyHint("touch", h, "visible"), false)
	eq(Runtime.keyHint("gamepad", { keyboard = "E" }, "visible"), false)
	eq(Runtime.keyHint("keyboard", h, "visible"), true)
end)

print(string.format("%d Tests, %d fehlgeschlagen", count, failures))
process.exit(if failures == 0 then 0 else 1)
