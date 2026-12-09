--!nocheck
-- Tests des Navigators (export/navigator/Core.luau, Ausbaustufe 10) mit Lune, ohne Roblox:
--   lune run tests/luau/navigator.spec.luau
-- Weg HUD -> Shop -> Bestaetigungsdialog -> zurueck, Sperre unter dem Dialog, Zurueck-Taste, eine page
-- zugleich, verzoegertes Einhaengen, fuenf Toasts geordnet.
local fs = require("@lune/fs")
local luau = require("@lune/luau")
local process = require("@lune/process")
local roblox = require("@lune/roblox")
local taskLib = require("@lune/task")

-- ChildAdded als Attrappe (Lune hat keine Events)
roblox.implementProperty("Folder", "ChildAdded", function()
	return { Connect = function() return { Disconnect = function() end } end }
end)

local bound = {}
local services = {
	ContextActionService = {
		BindActionAtPriority = function(_, name, fn, _touch, _prio, ...)
			bound[name] = { fn = fn, keys = { ... } }
		end,
		UnbindAction = function(_, name)
			bound[name] = nil
		end,
	},
	TweenService = {
		Create = function(_, instance, _info, goal)
			return {
				Play = function()
					for k, v in goal do
						instance[k] = v
					end
				end,
				Completed = { Once = function(_, fn) taskLib.defer(fn) end },
			}
		end,
	},
	GuiService = { SelectedObject = nil },
	UserInputService = { last = "Keyboard", GetLastInputType = function(self) return { Name = self.last } end },
}
local game = { GetService = function(_, n) return assert(services[n], n) end }

local env = setmetatable({
	game = game, task = taskLib, Instance = roblox.Instance, UDim = roblox.UDim, UDim2 = roblox.UDim2,
	Vector2 = roblox.Vector2, Color3 = roblox.Color3, Font = roblox.Font, Enum = roblox.Enum,
	TweenInfo = { new = function(...) return { ... } end },
}, { __index = _G })
local Core = luau.load(fs.readFile("export/navigator/Core.luau"), { debugName = "Core", environment = env })()

-- UI-Attrappen: mount legt eine ScreenGui an und merkt sich die Props (fuer Signale)
local mounts = {}
local function fakeModule(name, displayOrder)
	return {
		mount = function(folder, props)
			mounts[name] = (mounts[name] or 0) + 1
			local gui = roblox.Instance.new("ScreenGui")
			gui.Name = name
			gui.DisplayOrder = displayOrder or 0
			gui.Parent = folder
			local handle = { props = props }
			function handle.unmount()
				gui:Destroy()
			end
			function handle.patch(p)
				for k, v in p do
					handle.props[k] = v
				end
			end
			function handle.update(p)
				handle.props = p
			end
			return handle
		end,
	}
end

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

local purchases = 0
local nav = Core.new({
	uis = {
		HUD = { kind = "hud", module = function() return fakeModule("HUD") end },
		ShopUI = { kind = "page", module = function() return fakeModule("ShopUI", 1) end },
		InventoryUI = { kind = "page", module = function() return fakeModule("InventoryUI") end },
		ConfirmDialog = { kind = "modal", module = function() return fakeModule("ConfirmDialog") end },
	},
	transitions = {
		{ from = "HUD", signal = "OpenShop", action = "open", to = "ShopUI" },
		{ from = "ShopUI", signal = "PurchaseRequested", action = "open", to = "ConfirmDialog" },
		{ from = "ConfirmDialog", signal = "Cancel", action = "close" },
	},
	toasts = { max = 3, duration = 0.05 },
})
local playerGui = roblox.Instance.new("Folder")

local function gui(name)
	local folder = playerGui:FindFirstChild("RUI_" .. name)
	return folder and folder:FindFirstChild(name)
end

test("start: nur HUD eingehaengt, Zurueck nicht gebunden", function()
	nav.start(playerGui, { ShopUI = { onPurchaseRequested = function() purchases += 1 end } })
	assert(gui("HUD"), "HUD fehlt")
	eq(gui("ShopUI"), nil, "Shop erst beim Oeffnen")
	eq(mounts.ShopUI, nil)
	eq(bound.RUI_NavigatorBack, nil)
end)

test("HUD meldet OpenShop: Shop oeffnet als page, Zurueck gebunden", function()
	nav.handle("HUD").props.onOpenShop()
	assert(gui("ShopUI"), "Shop fehlt")
	eq(gui("ShopUI").DisplayOrder, 10 + 1, "page-Basis + eigene DisplayOrder")
	eq(table.concat(nav.stack(), ","), "ShopUI")
	assert(bound.RUI_NavigatorBack, "Zurueck-Taste gebunden")
end)

test("Shop meldet Kauf: Dialog als modal, Sperre darunter, Callback des Spiels laeuft", function()
	nav.handle("ShopUI").props.onPurchaseRequested({ itemId = "pet" })
	eq(purchases, 1, "Callback des Spiels")
	assert(gui("ConfirmDialog"), "Dialog fehlt")
	local blocker = playerGui:FindFirstChild("RUI_ModalBlocker")
	assert(blocker and blocker.Enabled, "Sperre fehlt")
	assert(blocker.DisplayOrder > gui("ShopUI").DisplayOrder, "Sperre ueber dem Shop")
	assert(blocker.DisplayOrder < gui("ConfirmDialog").DisplayOrder, "Sperre unter dem Dialog")
	eq(blocker.Blocker.Active, true)
	eq(table.concat(nav.stack(), ","), "ShopUI,ConfirmDialog")
end)

test("Zurueck-Taste schliesst den Dialog, dann den Shop", function()
	local action = bound.RUI_NavigatorBack
	eq(action.fn("RUI_NavigatorBack", roblox.Enum.UserInputState.Begin), roblox.Enum.ContextActionResult.Sink)
	eq(gui("ConfirmDialog"), nil, "Dialog ausgehaengt")
	eq(playerGui.RUI_ModalBlocker.Enabled, false, "Sperre aus")
	eq(table.concat(nav.stack(), ","), "ShopUI")
	action.fn("RUI_NavigatorBack", roblox.Enum.UserInputState.Begin)
	eq(gui("ShopUI"), nil)
	eq(#nav.stack(), 0)
	eq(bound.RUI_NavigatorBack, nil, "Taste wieder frei fuer das Spiel")
	assert(gui("HUD"), "HUD bleibt")
end)

test("Signal close schliesst die meldende UI", function()
	nav.open("ShopUI")
	nav.open("ConfirmDialog")
	nav.handle("ConfirmDialog").props.onCancel()
	eq(gui("ConfirmDialog"), nil)
	eq(table.concat(nav.stack(), ","), "ShopUI")
end)

test("hoechstens eine page: Inventar ersetzt den Shop", function()
	nav.open("InventoryUI")
	eq(gui("ShopUI"), nil)
	assert(gui("InventoryUI"))
	eq(table.concat(nav.stack(), ","), "InventoryUI")
	nav.back()
end)

test("fuenf Toasts: hoechstens drei sichtbar, in Reihenfolge, alle verschwinden", function()
	for i = 1, 5 do
		nav.toast("Meldung " .. i, if i == 5 then "error" else "success")
	end
	local list = playerGui.RUI_Toasts.List
	local function shown()
		local out = {}
		for _, f in list:GetChildren() do
			if f:IsA("Frame") then
				table.insert(out, f)
			end
		end
		table.sort(out, function(a, b) return a.LayoutOrder < b.LayoutOrder end)
		local texts = {}
		for _, f in out do
			table.insert(texts, f.Text.Text)
		end
		return texts
	end
	eq(table.concat(shown(), "|"), "Meldung 1|Meldung 2|Meldung 3")
	taskLib.wait(0.1)
	local second = shown()
	assert(#second <= 3 and #second >= 1, "zweite Welle")
	eq(second[#second], "Meldung 5", "Rest kommt in Reihenfolge")
	taskLib.wait(0.3)
	eq(#shown(), 0, "alle weg")
end)

test("stop: alles ausgehaengt", function()
	nav.stop()
	eq(#playerGui:GetChildren(), 0)
end)

test("Gamepad: Startauswahl beim Oeffnen, vorige Auswahl beim Schliessen zurueck", function()
	local function padModule(name)
		return {
			mount = function(folder)
				local gui = roblox.Instance.new("ScreenGui")
				gui.Name = name
				local other = roblox.Instance.new("TextButton")
				other.Name = "Other"
				other.Parent = gui
				local btn = roblox.Instance.new("TextButton")
				btn.Name = "Start"
				btn:AddTag("RUI_SelectStart")
				btn.Parent = gui
				gui.Parent = folder
				return { unmount = function() gui:Destroy() end, patch = function() end }
			end,
		}
	end
	local pg = roblox.Instance.new("Folder")
	local hudButton = roblox.Instance.new("TextButton")
	hudButton.Parent = pg
	local nav2 = Core.new({
		uis = {
			Shop = { kind = "page", module = function() return padModule("Shop") end },
			Dialog = { kind = "modal", module = function() return padModule("Dialog") end },
		},
		transitions = {},
	})
	nav2.start(pg, {})
	services.UserInputService.last = "Gamepad1"
	services.GuiService.SelectedObject = hudButton
	nav2.open("Shop")
	taskLib.wait()
	local shopStart = services.GuiService.SelectedObject
	eq(shopStart and shopStart.Name, "Start", "Start im Shop")
	nav2.open("Dialog")
	taskLib.wait()
	assert(services.GuiService.SelectedObject ~= shopStart and services.GuiService.SelectedObject.Name == "Start", "Start im Dialog")
	nav2.close("Dialog")
	eq(services.GuiService.SelectedObject, shopStart, "zurueck zum Shop")
	nav2.close("Shop")
	eq(services.GuiService.SelectedObject, hudButton, "zurueck zur Auswahl vor dem Shop")
	-- Maus: keine Auswahl setzen
	services.UserInputService.last = "MouseMovement"
	services.GuiService.SelectedObject = nil
	nav2.open("Shop")
	taskLib.wait()
	eq(services.GuiService.SelectedObject, nil, "keine Auswahl bei Maus")
	nav2.stop()
end)

print(string.format("%d Tests, %d fehlgeschlagen", count, failures))
process.exit(if failures == 0 then 0 else 1)
