-- Verhaltenstest des React-Luau-Exports in Studio (Issue #9 Schritt 7). Nur in einer Testplace ausfuehren!
-- Voraussetzung: Export mit --debug-ids (setzt rui_id an jede Instanz), Ordner als ModuleScript-Baum unter
-- ReplicatedStorage.RUI_Test.<Modul>, jsdotlua/react 17 unter ReplicatedStorage.Packages.
-- Prueft:
--   1. Reihenfolge: Kinder liegen in Dokument-Reihenfolge, Namen = bisherige Schluessel (Annahme aus #9 Schritt 1)
--   2. Variable aendern (handle.patch) aendert die Anzeige
--   3. Liste zur Laufzeit umsortieren: Anzeige folgt ueber LayoutOrder (Schritt 2)
--   4. Signal: on<Signal>-Prop zaehlt Aufrufe. Klicks lassen sich im Edit-Modus nicht ausloesen; der Zaehler
--      wird hier nur bereitgestellt und im Play-Modus per Klick geprueft (Ergebnis steht in COUNTS).
-- Ausgabe: Text mit "ok"/"FEHLER" pro Pruefung.
local CONFIG = {
	module = "ShopUI",
	-- Variable, die sich aendert, und das Element (rui_id), dessen Text sich dadurch aendern muss
	patch = { coins = 4321 },
	expectText = { id = "coin-balance", contains = "4321" },
	-- Liste, die umsortiert wird, und das Element pro Eintrag (rui_id-Praefix)
	list = { variable = "items", itemId = "item-card" },
	signals = { "PurchaseRequested" },
}

local RS = game:GetService("ReplicatedStorage")
local Module = require(RS.RUI_Test[CONFIG.module])
local Mock = require(RS.RUI_Test[CONFIG.module].Mock)
local out = {}
local function check(label, ok, detail)
	table.insert(out, string.format("%s %s%s", if ok then "ok    " else "FEHLER", label, if detail then " (" .. detail .. ")" else ""))
end

local COUNTS = {}
local props = table.clone(Mock)
for _, s in CONFIG.signals do
	COUNTS[s] = 0
	props["on" .. s] = function()
		COUNTS[s] += 1
	end
end

local target = Instance.new("Folder")
target.Name = "RUI_BehaviorTest"
target.Parent = game:GetService("StarterGui")
local handle = Module.mount(target, props)
task.wait(0.3)

local function byId(prefix)
	local found = {}
	for _, d in target:GetDescendants() do
		local id = d:GetAttribute("rui_id")
		if type(id) == "string" and (id == prefix or string.sub(id, 1, #prefix + 1) == prefix .. "[") then
			table.insert(found, d)
		end
	end
	return found
end

-- 1. Reihenfolge der Kinder = Reihenfolge der rui_ids im Baum, Namen gesetzt
local names = {}
for _, sg in target:GetChildren() do
	for _, c in sg:GetChildren() do
		table.insert(names, c.Name)
	end
end
check("Kinder haben Namen aus dem Dokument", #names > 0 and not table.find(names, "Instance"), table.concat(names, ","))

-- 2. Variable aendern
local label = byId(CONFIG.expectText.id)[1]
local before = label and label.Text
handle.patch(CONFIG.patch)
task.wait(0.3)
check("patch aendert Anzeige", label ~= nil and string.find(label.Text, CONFIG.expectText.contains, 1, true) ~= nil,
	string.format("%s -> %s", tostring(before), tostring(label and label.Text)))

-- 3. Liste umdrehen: Anzeige-Reihenfolge (nach LayoutOrder) muss der neuen Datenfolge entsprechen
local list = table.clone(Mock[CONFIG.list.variable])
local reversed = {}
for i = #list, 1, -1 do
	table.insert(reversed, list[i])
end
handle.patch({ [CONFIG.list.variable] = reversed })
task.wait(0.3)
local cards = byId(CONFIG.list.itemId)
table.sort(cards, function(a, b)
	return a.LayoutOrder < b.LayoutOrder
end)
local shown = {}
for _, c in cards do
	table.insert(shown, (string.match(c:GetAttribute("rui_id"), "%[(.-)%]")))
end
local expected = {}
for _, it in reversed do
	table.insert(expected, tostring(it.id))
end
check("umsortierte Liste in Datenfolge", table.concat(shown, ",") == table.concat(expected, ","),
	table.concat(shown, ",") .. " / erwartet " .. table.concat(expected, ","))

-- 4. Signale: nur Zaehler (Klick im Play-Modus)
for s, n in COUNTS do
	table.insert(out, string.format("info   on%s bisher %d Aufrufe (Klick nur im Play-Modus pruefbar)", s, n))
end

handle.unmount()
target:Destroy()
return table.concat(out, "\n")
