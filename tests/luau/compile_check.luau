--!nocheck
-- Prueft Luau-Dateien auf Syntaxfehler (kompiliert mit dem Luau-Compiler von Lune, fuehrt nichts aus):
--   lune run tests/luau/compile_check.luau <datei> [<datei> ...]
local fs = require("@lune/fs")
local luau = require("@lune/luau")
local process = require("@lune/process")

local bad = 0
for _, path in process.args do
	local ok, err = pcall(luau.compile, fs.readFile(path))
	if not ok then
		bad += 1
		print("FEHLER " .. path .. ": " .. tostring(err))
	end
end
print(string.format("%d Dateien, %d mit Syntaxfehlern", #process.args, bad))
process.exit(if bad == 0 then 0 else 1)
