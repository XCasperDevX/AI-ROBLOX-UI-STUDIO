--!nocheck
-- Liest eine .rbxm/.rbxmx und gibt den Baum als JSON aus (fuer tests/test_rbxm_export.py):
--   lune run tests/luau/inspect_model.luau <datei>
local fs = require("@lune/fs")
local process = require("@lune/process")
local roblox = require("@lune/roblox")
local serde = require("@lune/serde")

local function walk(inst)
	local e = { class = inst.ClassName, name = inst.Name, children = {} }
	local id = inst:GetAttribute("rui_id")
	if id then
		e.id = id
	end
	if inst:IsA("StyleRule") then
		e.selector = inst.Selector
		-- Lune liest PropertiesSerialize nicht direkt; im XML der Regel steht der Block
		local xml = roblox.serializeModel({ inst }, true)
		e.hasProperties = string.find(xml, 'name="PropertiesSerialize"', 1, true) ~= nil
	end
	if inst:IsA("StyleSheet") then
		local n = 0
		for _ in inst:GetAttributes() do
			n += 1
		end
		e.tokens = n
	end
	if inst:IsA("StyleLink") or inst:IsA("StyleDerive") then
		e.sheet = inst.StyleSheet and inst.StyleSheet.Name or nil
	end
	if inst:IsA("TextLabel") or inst:IsA("TextButton") then
		e.text = inst.Text
	end
	for _, c in inst:GetChildren() do
		table.insert(e.children, walk(c))
	end
	return e
end

local out = {}
for _, inst in roblox.deserializeModel(fs.readFile(process.args[1])) do
	table.insert(out, walk(inst))
end
print(serde.encode("json", out))
