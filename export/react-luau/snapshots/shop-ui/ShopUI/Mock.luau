-- ShopUI/Mock.luau: Mock-Daten.
-- Erzeugt von ai-roblox-ui-studio React-Luau-Export 0.1.0 (jsdotlua/react 17).
-- Quelle: Roblox UI Document "ShopUI", sha256 ae6d87637b5d7558, Roblox API 0.749.0.7491426.
-- Nicht von Hand aendern: das Dokument bearbeiten und neu exportieren.

-- Beispieldaten fuer externe State-Variablen (Preview, Studio-Test). Nicht im Spiel verwenden.
return {
	coins = 1250,
	items = { { icon = "rbxassetid://0", id = "sword", name = "Flammenschwert", price = 450 }, { icon = "rbxassetid://0", id = "pet", name = "Drachenbaby", price = 1200 } },
	onPurchaseRequested = function(payload: { [string]: any })
		print("[ShopUI] PurchaseRequested", payload)
	end,
}
