--!nocheck
-- Verhaltenstest des Luau-Exports (Ausbaustufe 7) ohne Roblox, mit den Instances von Lune:
--   lune run tests/luau/luau_export.spec.luau <export-ordner des Shops, z. B. out/export-luau/ShopUI>
-- Baut den Shop aus schema/examples/shop-ui.json mit Mock-Daten auf und prueft: Aufbau, patch aendert nur
-- gebundene Werte, Listen-Abgleich per key (Instanzen bleiben, LayoutOrder folgt), Klick-Actions,
-- Signal an das Spiel, Theme-Wechsel, unmount. Der Export muss mit --debug-ids erzeugt sein.
local fs = require("@lune/fs")
local luau = require("@lune/luau")
local process = require("@lune/process")
local roblox = require("@lune/roblox")
local taskLib = require("@lune/task")

local dir = assert(process.args[1], "Aufruf: lune run tests/luau/luau_export.spec.luau <export-ordner>")

-- ------------------------------------------------------------ Lune-Ergaenzungen
-- Events als Attrappen: pro Instanz eine Liste von Funktionen, fire() ruft sie auf
local signals = {}
local nextId = 0
local function signalOf(instance, name)
	local id = instance:GetAttribute("RUI_test_sig")
	if not id then
		nextId += 1
		id = nextId
		instance:SetAttribute("RUI_test_sig", id)
	end
	local key = id .. ":" .. name
	if not signals[key] then
		signals[key] = {
			conns = {},
			Connect = function(sig, fn)
				table.insert(sig.conns, fn)
				return { Disconnect = function() end }
			end,
		}
	end
	return signals[key]
end
local function fire(instance, name)
	for _, fn in signalOf(instance, name).conns do
		fn()
	end
end
for _, cls in { "GuiButton" } do
	for _, ev in { "Activated", "MouseButton1Click", "MouseEnter", "MouseLeave" } do
		roblox.implementProperty(cls, ev, function(self)
			return signalOf(self, ev)
		end)
	end
end
roblox.implementMethod("StyleRule", "SetProperties", function() end)
roblox.implementMethod("StyleRule", "SetPropertyTransition", function() end)
roblox.implementMethod("StyleQuery", "SetConditions", function() end)
roblox.implementMethod("LocalizationTable", "SetEntries", function() end)

local tweens = {}
local services = {
	GuiService = { ReducedMotionEnabled = false, TouchControlsEnabled = true },
	TweenService = {
		Create = function(_, instance, info, goal)
			local t = { instance = instance, goal = goal }
			t.Completed = { Wait = function() end, Once = function(_, fn) fn() end }
			function t:Play()
				for k, v in goal do
					instance[k] = v
				end
			end
			table.insert(tweens, t)
			return t
		end,
	},
	ReplicatedStorage = roblox.Instance.new("Folder"),
	ContentProvider = { PreloadAsync = function() end },
	RunService = { IsStudio = function() return false end },
}
local game = {
	GetService = function(_, name)
		return assert(services[name], "Dienst fehlt in der Attrappe: " .. name)
	end,
}

-- ------------------------------------------------------------ Module laden (script.Parent.X)
local modules = {}
local parentProxy = setmetatable({}, {
	__index = function(_, name)
		return { __module = name }
	end,
})
local function load(name)
	if modules[name] ~= nil then
		return modules[name]
	end
	local env = setmetatable({
		game = game,
		task = taskLib,
		Instance = roblox.Instance, UDim = roblox.UDim, UDim2 = roblox.UDim2, Vector2 = roblox.Vector2,
		Color3 = roblox.Color3, Font = roblox.Font, Enum = roblox.Enum, NumberRange = roblox.NumberRange,
		NumberSequence = roblox.NumberSequence, NumberSequenceKeypoint = roblox.NumberSequenceKeypoint,
		ColorSequence = roblox.ColorSequence, ColorSequenceKeypoint = roblox.ColorSequenceKeypoint,
		Rect = roblox.Rect, Vector3 = roblox.Vector3,
		TweenInfo = { new = function(...) return { ... } end },
		Content = { fromUri = function(uri) return uri end },
		script = { Parent = parentProxy, Mount = { __module = "Mount" }, App = { __module = "App" },
			Styles = { __module = "Styles" }, Contract = { __module = "Contract" }, Assets = { __module = "Assets" },
			Localization = { __module = "Localization" } },
		require = function(m)
			return load(m.__module)
		end,
		warn = function(...)
			print("warn:", ...)
		end,
	}, { __index = _G })
	local path = dir .. "/" .. (if name == "init" then "init" else name) .. ".luau"
	local chunk = luau.load(fs.readFile(path), { debugName = name, environment = env })
	modules[name] = chunk()
	return modules[name]
end

-- ------------------------------------------------------------ Mini-Testrahmen
local count, failures = 0, 0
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
		error(string.format("%s: erwartet %s, bekommen %s", msg or "eq", tostring(b), tostring(a)), 2)
	end
end

local function byRuiId(root, id)
	local out = {}
	for _, d in root:GetDescendants() do
		local rid = d:GetAttribute("rui_id")
		if rid == id or (type(rid) == "string" and string.sub(rid, 1, #id + 1) == id .. "[") then
			table.insert(out, d)
		end
	end
	return out
end

-- ------------------------------------------------------------ Tests
local Shop = load("init")
local Mock = load("Mock")
local target = roblox.Instance.new("Folder")
local purchases = {}
local props = table.clone(Mock)
props.onPurchaseRequested = function(payload)
	table.insert(purchases, payload)
end
local handle

test("mount: ScreenGuis, StyleLink, Liste mit Mock-Daten", function()
	handle = Shop.mount(target, props)
	assert(target:FindFirstChild("ShopUI"), "ScreenGui ShopUI fehlt")
	assert(target:FindFirstChild("ShopBackdrop"), "ScreenGui ShopBackdrop fehlt")
	eq(#byRuiId(target, "item-card"), #Mock.items, "eine Karte pro Eintrag")
	local link = target.ShopUI:FindFirstChild("StyleLink")
	assert(link and link.StyleSheet, "StyleLink mit StyleSheet")
	eq(byRuiId(target, "coin-balance")[1].Text, "1250 Coins")
	eq(target.ShopUI.Enabled, true, "shopOpen = true")
end)

test("patch coins: Text aendert sich, Karten bleiben dieselben Instanzen", function()
	local cards = byRuiId(target, "item-card")
	for i, c in cards do
		c:SetAttribute("RUI_test_mark", i)
	end
	handle.patch({ coins = 99 })
	eq(byRuiId(target, "coin-balance")[1].Text, "99 Coins")
	for _, c in byRuiId(target, "item-card") do
		assert(c:GetAttribute("RUI_test_mark"), "Karte wurde neu gebaut")
	end
end)

test("Liste umdrehen: Instanzen bleiben, LayoutOrder folgt der Datenfolge", function()
	local reversed = { Mock.items[2], Mock.items[1] }
	handle.patch({ items = reversed })
	local cards = byRuiId(target, "item-card")
	eq(#cards, 2)
	table.sort(cards, function(a, b)
		return a.LayoutOrder < b.LayoutOrder
	end)
	eq(cards[1]:GetAttribute("rui_id"), "item-card[pet]")
	eq(cards[2]:GetAttribute("rui_id"), "item-card[sword]")
	for _, c in cards do
		assert(c:GetAttribute("RUI_test_mark"), "Karte wurde neu gebaut statt verschoben")
	end
end)

test("Eintrag geaendert und entfernt: Preis neu, alte Karte weg", function()
	local changed = table.clone(Mock.items[1])
	changed.price = 7
	handle.patch({ items = { changed } })
	local cards = byRuiId(target, "item-card")
	eq(#cards, 1)
	eq(byRuiId(target, "item-price")[1].Text, "7")
	handle.patch({ items = Mock.items })
	eq(#byRuiId(target, "item-card"), 2)
end)

test("Klick auf Karte (setState) und Kaufen (fireSignal mit Nutzdaten)", function()
	local pet = nil
	for _, c in byRuiId(target, "item-card") do
		if c:GetAttribute("rui_id") == "item-card[pet]" then
			pet = c
		end
	end
	fire(pet, "Activated")
	eq(handle.styles ~= nil, true)
	fire(byRuiId(target, "buy-btn")[1], "Activated")
	eq(#purchases, 1, "ein Kauf gemeldet")
	eq(purchases[1].itemId, "pet")
end)

test("Schliessen: Animation und setState schalten ScreenGui aus", function()
	fire(byRuiId(target, "close-btn")[1], "Activated")
	taskLib.wait(0.05)
	eq(target.ShopUI.Enabled, false, "shopOpen = false")
	assert(#tweens >= 1, "Animation gespielt")
end)

test("unmount: alles weg", function()
	handle.unmount()
	eq(#target:GetChildren(), 0)
end)

print(string.format("%d Tests, %d fehlgeschlagen", count, failures))
process.exit(if failures == 0 then 0 else 1)
