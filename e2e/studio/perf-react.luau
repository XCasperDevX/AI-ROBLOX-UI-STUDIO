-- Messlauf Performance des React-Luau-Exports (Ausbaustufe 6, Schritt 4). Nur in einer Testplace!
-- Voraussetzung: Export mit --debug-ids unter ReplicatedStorage.RUI_Test.<Modul>, Pakete unter ReplicatedStorage.Packages.
-- Misst: Aufbauzeit (mount bis gerendert), Zeit fuer die Aenderung eines Werts (patch), Instanzzahl,
-- und wie oft Listeneintraege dabei neu gerendert wurden (Runtime.renders, Zaehler aus dem Export).
-- Ausgabe: JSON. Als e2e/fixtures/perf/<Modul>.json speichern; der Exportbericht zeigt die Werte dann an.
local CONFIG = {
	module = "ShopUI",
	patch = { coins = 999 }, -- ein einzelner Wert, der keinen Listeneintrag betrifft
	listVariable = "items", -- optional: Liste fuer den Grosstest
	bigList = 1000, -- Eintraege fuer den Grosstest (Mock-Eintrag wird vervielfaeltigt)
}

local RS = game:GetService("ReplicatedStorage")
local HttpService = game:GetService("HttpService")
local root = RS.RUI_Test[CONFIG.module]
local Module = require(root)
local Mock = require(root.Mock)
local Runtime = require(root:FindFirstChild("Runtime") or RS.Packages.SwissUIRuntime)

local function count(inst)
	return #inst:GetDescendants()
end
local function rendersTotal()
	local n = 0
	for _, v in Runtime.renders do
		n += v
	end
	return n
end

local result = { module = CONFIG.module, measuredAt = DateTime.now():ToIsoDate() }
local target = Instance.new("Folder")
target.Name = "RUI_PerfTest"
target.Parent = game:GetService("StarterGui")

local t0 = os.clock()
local handle = Module.mount(target, table.clone(Mock))
task.wait()
result.mountMs = (os.clock() - t0) * 1000
result.instances = count(target)

local before = rendersTotal()
t0 = os.clock()
handle.patch(CONFIG.patch)
task.wait()
result.patchMs = (os.clock() - t0) * 1000
result.rowRendersOnPatch = rendersTotal() - before

if CONFIG.listVariable and Mock[CONFIG.listVariable] and #Mock[CONFIG.listVariable] > 0 then
	local big = {}
	local sample = Mock[CONFIG.listVariable]
	for i = 1, CONFIG.bigList do
		local item = table.clone(sample[(i - 1) % #sample + 1])
		if item.id ~= nil then
			item.id = tostring(item.id) .. "_" .. i
		end
		big[i] = item
	end
	t0 = os.clock()
	handle.patch({ [CONFIG.listVariable] = big })
	task.wait()
	result.bigList = { entries = CONFIG.bigList, patchMs = (os.clock() - t0) * 1000, instances = count(target) }
	-- Scrollen: Instanzzahl muss bei virtuellen Listen gleich bleiben
	local scroller = target:FindFirstChildWhichIsA("ScrollingFrame", true)
	if scroller then
		local samples = {}
		for _, y in { 0, 5000, 20000 } do
			scroller.CanvasPosition = Vector2.new(0, y)
			task.wait(0.1)
			table.insert(samples, count(target))
		end
		result.bigList.instancesWhileScrolling = samples
	end
end

handle.unmount()
target:Destroy()
return HttpService:JSONEncode(result)
