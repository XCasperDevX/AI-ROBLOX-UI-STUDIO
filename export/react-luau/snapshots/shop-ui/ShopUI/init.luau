-- ShopUI/init.luau: Einstieg: mount(), App, Styles.
-- Erzeugt von swissui-studio React-Luau-Export 0.2.0 (jsdotlua/react 17).
-- Quelle: Roblox UI Document "ShopUI", Roblox API 0.749.0.7491426. Hash des Dokuments: Manifest.luau.
-- Nicht von Hand aendern: das Dokument bearbeiten und neu exportieren.

local Packages = game:GetService("ReplicatedStorage"):WaitForChild("Packages")
local React = require(Packages.React)
local ReactRoblox = require(Packages.ReactRoblox)

local App = require(script.App)
local Styles = require(script.Styles)
local Localization = require(script.Localization)

local ShopUI = {}
ShopUI.App = App
ShopUI.Styles = Styles
ShopUI.name = "ShopUI"
ShopUI.features = { "particle-emitter-2d:studio-beta" }

export type Handle = {
	styles: Styles.Handle,
	update: (props: { [string]: any }?) -> (),
	setTheme: (themeId: string) -> (),
	unmount: () -> (),
}

-- Haengt die UI in target ein (im Spiel: PlayerGui). props = externe State-Werte und on<Signal>-Callbacks.
-- StyleSheets landen in styleParent (Standard: ReplicatedStorage), damit StyleLinks sie finden.
function ShopUI.mount(target: Instance, props: { [string]: any }?, styleParent: Instance?): Handle
	local styles = Styles.build(styleParent or game:GetService("ReplicatedStorage"))
	local localization = Localization.build()
	local root = ReactRoblox.createRoot(Instance.new("Folder"))
	local current: { [string]: any } = props or {}
	local function render()
		local appProps = table.clone(current)
		appProps.styles = styles
		appProps.localization = localization
		root:render(ReactRoblox.createPortal(React.createElement(App, appProps), target))
	end
	render()
	local handle = {} :: Handle
	handle.styles = styles
	function handle.update(newProps: { [string]: any }?)
		current = newProps or {}
		render()
	end
	function handle.setTheme(themeId: string)
		styles.setTheme(themeId)
	end
	function handle.unmount()
		root:unmount()
		styles.destroy()
		if localization then
			localization:Destroy()
		end
	end
	return handle
end

return ShopUI
