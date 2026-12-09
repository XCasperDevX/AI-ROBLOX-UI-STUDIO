--!nocheck
-- Roblox UI Document -> Modelldatei (.rbxm oder .rbxmx), ohne Roblox Studio.
--   lune run tools/lune/build_rbxm.luau <dokument.json> <ziel.rbxm|.rbxmx>
-- Das Dokument muss aufgeloest sein (Design-Imports und Komponenten eingesetzt), das macht
-- `python ai/rui.py export <dok> --format rbxm`. Gebaut wird mit demselben Importer wie in Studio
-- (e2e/studio/importer.luau), hier mit den Roblox-Typen von Lune (@lune/roblox).
--
-- Lune kennt StyleRule:SetProperties nicht. Die Regel-Properties sind in der Datei ein
-- Attribut-Block (PropertiesSerialize, gleiches Format wie AttributesSerialize). Wir legen ihn
-- ueber einen Hilfsordner mit Attributen an und tauschen ihn im XML ein, dann wird binaer gespeichert.
-- Ausgabe auf stdout: eine JSON-Zeile { ok, out, instances, log }.
local fs = require("@lune/fs")
local luau = require("@lune/luau")
local process = require("@lune/process")
local roblox = require("@lune/roblox")
local serde = require("@lune/serde")
local stdio = require("@lune/stdio")

local args = process.args
if #args < 2 then
	stdio.ewrite("Aufruf: lune run tools/lune/build_rbxm.luau <dokument.json> <ziel.rbxm|.rbxmx>\n")
	process.exit(2)
end
local docPath, outPath = args[1], args[2]
local asXml = string.sub(outPath, -6) == ".rbxmx"

local here = string.match(debug.info(1, "s"), "^(.*)[/\\]") or "."
local importerPath = "e2e/studio/importer.luau"
if not fs.isFile(importerPath) then
	importerPath = here .. "/../../e2e/studio/importer.luau"
end

local log = {}
local function note(fmt, ...)
	table.insert(log, string.format(fmt, ...))
end

-- Attribut-Block (base64) fuer eine Tabelle Name -> Wert, ueber einen Hilfsordner
local function attributeBlob(values)
	local f = roblox.Instance.new("Folder")
	local any = false
	for k, v in values do
		local ok, err = pcall(function()
			f:SetAttribute(k, v)
		end)
		if ok then
			any = true
		else
			note("Wert %s nicht speicherbar: %s", k, tostring(err))
		end
	end
	if not any then
		return nil
	end
	local xml = roblox.serializeModel({ f }, true)
	return string.match(xml, '<BinaryString name="AttributesSerialize">([^<]*)</BinaryString>')
end

local ruleBlobs = {} -- Attribut-Block der Markierung -> Block der Regel-Properties
local ruleCount = 0

roblox.implementMethod("StyleRule", "SetProperties", function(self, props)
	ruleCount += 1
	local marker = "rule" .. ruleCount
	local blob = attributeBlob(props)
	if blob then
		self:SetAttribute("RUI_rule", marker)
		ruleBlobs[assert(attributeBlob({ RUI_rule = marker }))] = blob
	end
end)
roblox.implementMethod("StyleRule", "SetPropertyTransition", function(self, name)
	note("Transition %s auf %s nicht in der Modelldatei (Lune kann sie nicht speichern)", name, self.Name)
end)
-- Bedingungen sind in der Datei eigene Properties der StyleQuery (MinSize, MaxSize, PreferredInput, ...)
roblox.implementMethod("StyleQuery", "SetConditions", function(self, conds)
	for k, v in conds do
		local ok = pcall(function()
			-- Enum-Werte als Zahl: Lune kann EnumItem-Properties sonst nicht speichern
			self[k] = if typeof(v) == "EnumItem" then v.Value else v
		end)
		if not ok then
			note("StyleQuery %s: Bedingung %s nicht in der Modelldatei", self.Name, k)
		end
	end
end)

local env = setmetatable({
	Instance = roblox.Instance,
	UDim = roblox.UDim,
	UDim2 = roblox.UDim2,
	Vector2 = roblox.Vector2,
	Color3 = roblox.Color3,
	NumberRange = roblox.NumberRange,
	NumberSequence = roblox.NumberSequence,
	NumberSequenceKeypoint = roblox.NumberSequenceKeypoint,
	ColorSequence = roblox.ColorSequence,
	ColorSequenceKeypoint = roblox.ColorSequenceKeypoint,
	Font = roblox.Font,
	Enum = roblox.Enum,
	TweenInfo = { new = function() return nil end },
	-- Content-Properties nimmt Lune als String; fromUri gibt deshalb den String zurueck
	Content = { fromUri = function(uri) return uri end },
}, { __index = _G })

-- SelectorError berechnet nur die Engine (Lune hat keinen Wert); Selektoren prueft der Validator
local source, patched = string.gsub(fs.readFile(importerPath), "r%.SelectorError ~= \"\"", "false")
assert(patched == 1, "importer.luau: SelectorError-Pruefung nicht gefunden")
local chunk = luau.load(source, { debugName = "importer", environment = env })
local Importer = chunk()

local doc = serde.decode("json", fs.readFile(docPath))
local guiParent = roblox.Instance.new("Folder")
local styleParent = roblox.Instance.new("Folder")
local ok, result = pcall(Importer.import, doc, guiParent, styleParent)
if not ok then
	stdio.ewrite("Import fehlgeschlagen: " .. tostring(result) .. "\n")
	process.exit(1)
end
for _, line in result do
	-- nur die erste Zeile (Lune haengt bei Fehlern den Stack an)
	table.insert(log, (string.gsub(string.match(line, "^[^\n]*"), "runtime error: ", "")))
end

local roots = {}
for _, c in guiParent:GetChildren() do
	table.insert(roots, c)
end
for _, c in styleParent:GetChildren() do
	table.insert(roots, c)
end
local count = 0
for _, r in roots do
	count += 1 + #r:GetDescendants()
end

-- Regel-Properties eintauschen: die Markierung (einziges Attribut der Regel) wird zu PropertiesSerialize
local xml = roblox.serializeModel(roots, true)
xml = string.gsub(xml, '<BinaryString name="AttributesSerialize">([^<]*)</BinaryString>', function(b64)
	local blob = ruleBlobs[b64]
	if blob then
		return '<BinaryString name="PropertiesSerialize">' .. blob .. "</BinaryString>"
	end
	return nil
end)

if asXml then
	fs.writeFile(outPath, xml)
else
	fs.writeFile(outPath, roblox.serializeModel(roblox.deserializeModel(xml)))
end
print(serde.encode("json", { ok = true, out = outPath, instances = count, log = log }))
