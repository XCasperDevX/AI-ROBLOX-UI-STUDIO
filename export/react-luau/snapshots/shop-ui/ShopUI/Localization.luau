-- ShopUI/Localization.luau: LocalizationTable mit allen Texten des Dokuments.
-- Erzeugt von ai-roblox-ui-studio React-Luau-Export 0.1.0 (jsdotlua/react 17).
-- Quelle: Roblox UI Document "ShopUI", sha256 b552069ec89d454a, Roblox API 0.749.0.7491426.
-- Nicht von Hand aendern: das Dokument bearbeiten und neu exportieren.

local Localization = {}

function Localization.build(): LocalizationTable
	local localizationTable = Instance.new("LocalizationTable")
	localizationTable.Name = "ShopUI_Localization"
	localizationTable.SourceLocaleId = "de-ch"
	localizationTable:SetEntries({
		{ Key = "shop.buy", Source = "Kaufen", Context = "", Example = "", Values = { en = "Buy" } },
		{ Key = "shop.title", Source = "Shop", Context = "", Example = "", Values = { en = "Shop", fr = "Boutique" } },
	})
	return localizationTable
end

return Localization
