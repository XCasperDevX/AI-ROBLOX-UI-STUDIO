-- Laufzeit-Hilfen fuer den React-Luau-Export von swissui-studio.
-- Wird in jeden Export kopiert (runtime "embedded") oder einmal als Wally-Paket roswiss/swissui-runtime
-- geladen (runtime "package"). Kein React noetig: nur native Instances.

local GuiService = game:GetService("GuiService")
local TweenService = game:GetService("TweenService")

local Runtime = {}

-- Version der Runtime (SemVer). Exporte nennen die Mindestversion, die sie brauchen (Runtime.check).
-- Gleiche Nummer in wally.toml. Neue Funktionen: Minor erhoehen; geaenderte Schnittstelle: Major.
Runtime.version = "1.3.0"

local function parseVersion(text: string): { number }
	local out = {}
	for part in string.gmatch(text, "%d+") do
		table.insert(out, tonumber(part) :: number)
	end
	return out
end

-- Prueft beim Laden, ob diese Runtime fuer einen Export reicht. Gleiche Major-Version, sonst mindestens min.
function Runtime.check(min: string, uiName: string)
	local have, need = parseVersion(Runtime.version), parseVersion(min)
	local ok = (have[1] or 0) == (need[1] or 0)
	if ok then
		for i = 2, 3 do
			local h, n = have[i] or 0, need[i] or 0
			if h ~= n then
				ok = h > n
				break
			end
		end
	end
	if not ok then
		error(string.format(
			"[SwissUI-Studio] %s braucht die Runtime %s (gleiche Hauptversion, mindestens diese), geladen ist %s. Paket aktualisieren (wally install) oder neu exportieren.",
			uiName,
			min,
			Runtime.version
		), 2)
	end
end

export type Animation = {
	target: string,
	tween: TweenInfo,
	from: { [string]: any }?,
	to: { [string]: any },
	reducedMotion: string,
	andThen: string?,
}

-- Ersetzt {value} im Template, ohne Muster-Sonderzeichen zu interpretieren.
function Runtime.format(template: string, value: any): string
	local text = tostring(value)
	local out = {}
	local pos = 1
	while true do
		local s, e = string.find(template, "{value}", pos, true)
		if not s then
			break
		end
		table.insert(out, string.sub(template, pos, s - 1))
		table.insert(out, text)
		pos = e + 1
	end
	table.insert(out, string.sub(template, pos))
	return table.concat(out)
end

-- Content-Wert fuer Properties vom Typ Content (z. B. ImageContent, TextureContent).
function Runtime.content(uri: string?): Content
	if uri == nil or uri == "" then
		return Content.none
	end
	return Content.fromUri(uri)
end

-- Tags mit Bindungen: feste Tags plus Werte aus dem State (String oder Liste von Strings), leere fallen weg.
function Runtime.tags(parts: { any }): string
	local out = {}
	for _, p in parts do
		for _, t in (if type(p) == "table" then p else { p }) do
			if type(t) == "string" and t ~= "" then
				table.insert(out, t)
			end
		end
	end
	return table.concat(out, " ")
end

-- Kinder-Listen in Reihenfolge aneinanderhaengen (feste Kinder und wiederholte Kinder).
-- Kinder sind Listen, keine Tabellen mit Namen als Schluessel: nur so legt React die Instances
-- in Dokument-Reihenfolge an, und Roblox stapelt Geschwister mit gleichem ZIndex danach (Issue #7).
-- Jedes Element traegt seinen React-Key als Prop `key`, React Roblox setzt ihn als Instance-Namen.
function Runtime.children(...: { any }): { any }
	local out = {}
	for i = 1, select("#", ...) do
		local part = select(i, ...)
		for _, child in part do
			table.insert(out, child)
		end
	end
	return out
end

-- Wiederholt ein Element pro Listeneintrag, in Listen-Reihenfolge. render gibt das Element mit `key` zurueck.
function Runtime.list(items: { any }?, render: (item: any, index: number) -> any): { any }
	local out = {}
	for index, item in items or {} do
		table.insert(out, render(item, index))
	end
	return out
end

-- StyleRule als native Instance (Selector, Priority, Properties, Transitions).
function Runtime.rule(
	parent: Instance,
	name: string,
	selector: string,
	priority: number,
	properties: { [string]: any },
	transitions: { [string]: TweenInfo }?,
	defaultTransition: TweenInfo?
): StyleRule
	local rule = Instance.new("StyleRule")
	rule.Name = name
	rule.Selector = selector
	if priority ~= 0 then
		rule.Priority = priority
	end
	rule:SetProperties(properties)
	if transitions then
		for property, info in transitions do
			rule:SetPropertyTransition(property, info)
		end
	end
	if defaultTransition then
		rule:SetDefaultPropertyTransition(defaultTransition)
	end
	rule.Parent = parent
	return rule
end

-- StyleDerive als Kind eines StyleSheets.
function Runtime.derive(sheet: StyleSheet, name: string, source: StyleSheet, priority: number?): StyleDerive
	local derive = Instance.new("StyleDerive")
	derive.Name = name
	derive.StyleSheet = source
	if priority ~= nil then
		derive.Priority = priority
	end
	derive.Parent = sheet
	return derive
end

-- Sammelt SelectorError aller StyleRules (erst nach dem Einhaengen aussagekraeftig).
function Runtime.selectorErrors(root: Instance): { string }
	local out = {}
	for _, d in root:GetDescendants() do
		if d:IsA("StyleRule") and d.SelectorError ~= "" then
			table.insert(out, string.format("%s (%s): %s", d.Name, d.Selector, d.SelectorError))
		end
	end
	table.sort(out)
	return out
end

-- Setzt eine Service-Property und gibt den vorherigen Wert zurueck (pcall: z. B. im Edit-Modus gesperrt).
function Runtime.setService(service: Instance, property: string, value: any): (boolean, any)
	local okGet, previous = pcall(function()
		return (service :: any)[property]
	end)
	local okSet = pcall(function()
		(service :: any)[property] = value
	end)
	return okGet and okSet, previous
end

-- Spielt eine Animation auf einer Instance. Beachtet GuiService.ReducedMotionEnabled:
-- skip = nichts tun, instant = Zielwerte sofort setzen, keep = trotzdem animieren.
function Runtime.animate(instance: Instance?, animation: Animation): Tween?
	if instance == nil then
		return nil
	end
	local reduced = GuiService.ReducedMotionEnabled
	if reduced and animation.reducedMotion == "skip" then
		return nil
	end
	if animation.from then
		for property, value in animation.from do
			(instance :: any)[property] = value
		end
	end
	if reduced and animation.reducedMotion == "instant" then
		for property, value in animation.to do
			(instance :: any)[property] = value
		end
		return nil
	end
	local tween = TweenService:Create(instance, animation.tween, animation.to)
	tween:Play()
	return tween
end

-- ------------------------------------------------------------ Ausbaustufe 6: Performance

-- Zaehlt, wie oft ein Listeneintrag gerendert wurde (nur Exporte mit debugIds rufen das auf).
Runtime.renders = {} :: { [string]: number }
function Runtime.countRender(id: string)
	Runtime.renders[id] = (Runtime.renders[id] or 0) + 1
end

export type VirtualGeometry = {
	count: number, -- Eintraege der Liste
	columns: number, -- Eintraege pro Zeile (Liste: 1)
	stride: number, -- Zeilenhoehe inkl. Abstand in Pixeln (0 = noch nicht gemessen)
	gap: number, -- Abstand zwischen Zeilen
	viewport: number, -- sichtbare Hoehe
	scroll: number, -- CanvasPosition.Y
	padTop: number,
	padBottom: number,
}
export type VirtualWindow = { first: number, last: number, offset: number, canvas: number }

-- Reine Rechnung: welche Eintraege werden gebaut (first..last), wie weit nach unten verschoben (offset)
-- und wie hoch die Scrollflaeche ist (canvas). overscan = Zeilen Rand ober- und unterhalb.
function Runtime.virtualWindow(g: VirtualGeometry, overscan: number?): VirtualWindow
	local extra = overscan or 2
	local cols = math.max(1, math.floor(g.columns))
	if g.count <= 0 then
		return { first = 1, last = 0, offset = 0, canvas = g.padTop + g.padBottom }
	end
	local rows = math.ceil(g.count / cols)
	if g.stride <= 0 then
		-- noch nicht gemessen: die ersten Zeilen bauen, danach wird gemessen
		return { first = 1, last = math.min(g.count, cols * (extra + 1)), offset = 0, canvas = 0 }
	end
	local top = g.scroll - g.padTop
	local firstRow = math.clamp(math.floor(top / g.stride) - extra, 0, rows - 1)
	local lastRow = math.clamp(math.floor((top + g.viewport) / g.stride) + extra, firstRow, rows - 1)
	return {
		first = firstRow * cols + 1,
		last = math.min(g.count, (lastRow + 1) * cols),
		offset = firstRow * g.stride,
		canvas = g.padTop + g.padBottom + math.max(0, rows * g.stride - g.gap),
	}
end

-- Wie Runtime.list, aber nur fuer die Eintraege first..last eines Fensters (Index bleibt der Listenindex).
function Runtime.range(items: { any }?, window: VirtualWindow, render: (item: any, index: number) -> any): { any }
	local out = {}
	local list = items or {}
	for index = window.first, math.min(window.last, #list) do
		table.insert(out, render(list[index], index))
	end
	return out
end

local basePadding = setmetatable({}, { __mode = "k" }) :: any

local function px(u: UDim, size: number): number
	return u.Scale * size + u.Offset
end

-- Der ScrollingFrame zu einem Listen-Behaelter: der Behaelter selbst oder sein Eltern-Objekt.
local function scrollerOf(container: Instance): ScrollingFrame?
	if container:IsA("ScrollingFrame") then
		return container
	end
	local parent = container.Parent
	return if parent and parent:IsA("ScrollingFrame") then parent else nil
end

-- Misst Zellgroesse, Spalten und Abstaende am echten Behaelter (Werte inkl. StyleRules).
-- container = Eltern-Objekt der Eintraege (ScrollingFrame oder Frame darin), enthaelt das Layout.
function Runtime.measureVirtual(container: GuiObject, count: number): VirtualGeometry
	local scroller = scrollerOf(container) :: ScrollingFrame
	local win = scroller.AbsoluteWindowSize
	-- Lage des Behaelters in der Scrollflaeche (0, wenn er selbst scrollt)
	local top = if container == scroller then 0
		else container.AbsolutePosition.Y - scroller.AbsolutePosition.Y + scroller.CanvasPosition.Y
	local width = if container == scroller then win.X else container.AbsoluteSize.X
	local pad = container:FindFirstChildWhichIsA("UIPadding")
	if not pad then
		pad = Instance.new("UIPadding")
		pad.Name = "VirtualOffset"
		pad.Parent = container
	end
	local base = basePadding[container]
	if not base then
		base = { top = px(pad.PaddingTop, win.Y), bottom = px(pad.PaddingBottom, win.Y) }
		basePadding[container] = base
	end
	local inner = width - px(pad.PaddingLeft, width) - px(pad.PaddingRight, width)
	local g: VirtualGeometry = {
		count = count, columns = 1, stride = 0, gap = 0, viewport = win.Y,
		scroll = scroller.CanvasPosition.Y - top, padTop = base.top, padBottom = base.bottom,
	}
	local grid = container:FindFirstChildWhichIsA("UIGridLayout")
	if grid then
		local cell = grid.AbsoluteCellSize
		local gapX, gapY = px(grid.CellPadding.X, width), px(grid.CellPadding.Y, win.Y)
		local cols = if cell.X + gapX > 0 then math.floor((inner + gapX) / (cell.X + gapX)) else 1
		if grid.FillDirectionMaxCells > 0 then
			cols = math.min(cols, grid.FillDirectionMaxCells)
		end
		g.columns, g.gap = math.max(1, cols), gapY
		g.stride = if cell.Y > 0 then cell.Y + gapY else 0
		return g
	end
	local list = container:FindFirstChildWhichIsA("UIListLayout")
	g.gap = if list then px(list.Padding, win.Y) else 0
	for _, child in container:GetChildren() do
		if child:IsA("GuiObject") and child.Visible and child.AbsoluteSize.Y > 0 then
			g.stride = child.AbsoluteSize.Y + g.gap
			break
		end
	end
	return g
end

-- Setzt Verschiebung (PaddingTop) und Hoehe der Scrollflaeche fuer ein Fenster.
function Runtime.applyVirtual(container: GuiObject, g: VirtualGeometry, w: VirtualWindow)
	local scroller = scrollerOf(container) :: ScrollingFrame
	local pad = container:FindFirstChildWhichIsA("UIPadding")
	if pad then
		pad.PaddingTop = UDim.new(0, g.padTop + w.offset)
	end
	if w.canvas > 0 then
		local top = if container == scroller then 0
			else container.AbsolutePosition.Y - scroller.AbsolutePosition.Y + scroller.CanvasPosition.Y
		local cs = scroller.CanvasSize
		scroller.AutomaticCanvasSize = Enum.AutomaticSize.None
		scroller.CanvasSize = UDim2.new(cs.X.Scale, cs.X.Offset, 0, top + w.canvas)
	end
end

-- React-Hook fuer repeat.virtual: gibt das Fenster und einen ref fuer den Behaelter der Eintraege zurueck.
-- Baut neu, nur wenn sich first/last aendern (nicht bei jedem Scroll-Pixel).
function Runtime.useVirtual(React: any, count: number, overscan: number?): (VirtualWindow, (instance: Instance?) -> ())
	local container, setContainer = React.useState(nil)
	local window, setWindow = React.useState({ first = 1, last = math.min(count, 20), offset = 0, canvas = 0 })
	React.useEffect(function()
		if not container then
			return nil
		end
		local tries = 0
		local alive = true
		local function update()
			if not alive then
				return
			end
			local g = Runtime.measureVirtual(container, count)
			local w = Runtime.virtualWindow(g, overscan)
			Runtime.applyVirtual(container, g, w)
			setWindow(function(old)
				if old.first == w.first and old.last == w.last and old.offset == w.offset then
					return old
				end
				return w
			end)
			if g.stride <= 0 and count > 0 and tries < 5 then
				tries += 1
				task.defer(update) -- Zeilen sind noch nicht da: nach dem naechsten Bild erneut messen
			end
		end
		local frame = scrollerOf(container)
		if not frame then
			warn("[SwissUI] repeat.virtual: kein ScrollingFrame gefunden")
			return nil
		end
		local conns = {
			frame:GetPropertyChangedSignal("CanvasPosition"):Connect(update),
			frame:GetPropertyChangedSignal("AbsoluteWindowSize"):Connect(update),
			container:GetPropertyChangedSignal("AbsoluteSize"):Connect(update),
		}
		update()
		return function()
			alive = false
			for _, c in conns do
				c:Disconnect()
			end
		end
	end, { container, count })
	local ref = React.useCallback(function(instance: Instance?)
		setContainer(instance)
	end, {})
	return window, ref
end

-- ------------------------------------------------------------ Ausbaustufe 11: Juice (Ton, Haptik, Zaehler)

local sounds: { [string]: Sound } = {}
-- Spielt einen UI-Ton nur fuer diesen Spieler (SoundService:PlayLocalSound). Leere URI = nichts.
function Runtime.playSound(uri: string?, volume: number?)
	if uri == nil or uri == "" then
		return
	end
	local SoundService = game:GetService("SoundService")
	local sound = sounds[uri]
	if sound == nil or sound.Parent == nil then
		sound = Instance.new("Sound")
		sound.Name = "RUI_Sound"
		sound.SoundId = uri
		sound.Parent = SoundService
		sounds[uri] = sound
	end
	sound.Volume = volume or 0.5
	SoundService:PlayLocalSound(sound)
end

local HAPTIC = { light = 0.3, medium = 0.6, heavy = 1 }
-- Kurze Vibration am Gamepad (wenn unterstuetzt). Ohne Unterstuetzung passiert nichts.
function Runtime.haptic(strength: string?, duration: number?)
	local ok, HapticService = pcall(game.GetService, game, "HapticService")
	if not ok or not HapticService then
		return
	end
	local pad = Enum.UserInputType.Gamepad1
	local okSupported, supported = pcall(HapticService.IsVibrationSupported, HapticService, pad)
	if not okSupported or not supported then
		return
	end
	local amount = HAPTIC[strength or "light"] or 0.3
	local motor = if amount >= 0.6 then Enum.VibrationMotor.Large else Enum.VibrationMotor.Small
	if not HapticService:IsMotorSupported(pad, motor) then
		return
	end
	HapticService:SetMotor(pad, motor, amount)
	task.delay(duration or 0.08, function()
		HapticService:SetMotor(pad, motor, 0)
	end)
end

-- Wert waehrend eines Zaehlers: ganze Zahlen bleiben ganz (Coins), sonst weich.
function Runtime.countStep(from: number, to: number, alpha: number): number
	local t = 1 - (1 - math.clamp(alpha, 0, 1)) ^ 3 -- Cubic Out
	local v = from + (to - from) * t
	if from % 1 == 0 and to % 1 == 0 then
		v = if to >= from then math.floor(v) else math.ceil(v)
	end
	return if alpha >= 1 then to else v
end

-- Zaehlt von from nach to und ruft onStep pro Bild. Gibt eine Funktion zum Abbrechen zurueck.
-- Reduzierte Bewegung oder Dauer 0: sofort der Endwert.
function Runtime.countUp(from: number, to: number, duration: number, onStep: (value: number) -> ()): () -> ()
	if from == to or duration <= 0 or GuiService.ReducedMotionEnabled then
		onStep(to)
		return function() end
	end
	local RunService = game:GetService("RunService")
	local elapsed = 0
	local conn
	conn = RunService.Heartbeat:Connect(function(dt: number)
		elapsed += dt
		local alpha = elapsed / duration
		onStep(Runtime.countStep(from, to, alpha))
		if alpha >= 1 then
			conn:Disconnect()
		end
	end)
	return function()
		conn:Disconnect()
	end
end

-- React-Hook: zeigt den Wert mit Zaehler. Startet beim ersten Rendern ohne Zaehler (kein Hochzaehlen ab 0).
function Runtime.useCountUp(React: any, value: number, duration: number): number
	local shown, setShown = React.useState(value)
	local last = React.useRef(value)
	React.useEffect(function()
		local from = last.current
		last.current = value
		if type(value) ~= "number" or type(from) ~= "number" then
			setShown(value)
			return nil
		end
		return Runtime.countUp(from, value, duration, setShown)
	end, { value })
	return shown
end

-- ------------------------------------------------------------ Ausbaustufe 12: Eingabegeraet und Tasten-Hinweise

local KEYBOARD_INPUTS = { Keyboard = true, MouseButton1 = true, MouseButton2 = true, MouseButton3 = true, MouseMovement = true, MouseWheel = true }
local function kindOf(t: EnumItem): string?
	local name = t.Name
	if string.sub(name, 1, 7) == "Gamepad" then
		return "gamepad"
	elseif name == "Touch" then
		return "touch"
	elseif KEYBOARD_INPUTS[name] then
		return "keyboard"
	end
	return nil
end

-- Zuletzt benutztes Eingabegeraet: "keyboard", "gamepad" oder "touch".
function Runtime.inputKind(): string
	local UserInputService = game:GetService("UserInputService")
	local kind = kindOf(UserInputService:GetLastInputType())
	if kind then
		return kind
	end
	if UserInputService.GamepadEnabled and not UserInputService.KeyboardEnabled then
		return "gamepad"
	end
	return if UserInputService.TouchEnabled and not UserInputService.KeyboardEnabled then "touch" else "keyboard"
end

-- Ruft onChange(kind) bei jedem Wechsel des Eingabegeraets auf. Gibt die Verbindung zurueck.
function Runtime.onInputKind(onChange: (kind: string) -> ()): RBXScriptConnection
	local UserInputService = game:GetService("UserInputService")
	local last = Runtime.inputKind()
	return UserInputService.LastInputTypeChanged:Connect(function(t: EnumItem)
		local kind = kindOf(t)
		if kind and kind ~= last then
			last = kind
			onChange(kind)
		end
	end)
end

-- React-Hook: Eingabegeraet als State.
function Runtime.useInputKind(React: any): string
	local kind, setKind = React.useState(Runtime.inputKind)
	React.useEffect(function()
		local conn = Runtime.onInputKind(setKind)
		return function()
			conn:Disconnect()
		end
	end, {})
	return kind
end

export type KeyHint = { gamepad: string?, keyboard: string? }
-- Wert eines Tasten-Hinweises: image = Roblox-Symbol des Gamepad-Knopfs (sonst ""),
-- text = Taste der Tastatur (sonst ""), visible = es gibt einen Hinweis fuer das aktuelle Geraet.
function Runtime.keyHint(kind: string, hint: KeyHint, mode: string): any
	if mode == "visible" then
		return (kind == "gamepad" and hint.gamepad ~= nil) or (kind == "keyboard" and hint.keyboard ~= nil)
	end
	if mode == "image" then
		if kind ~= "gamepad" or not hint.gamepad then
			return ""
		end
		local ok, image = pcall(function()
			return game:GetService("UserInputService"):GetImageForKeyCode((Enum.KeyCode :: any)[hint.gamepad])
		end)
		return if ok and image then image else ""
	end
	if kind ~= "keyboard" or not hint.keyboard then
		return ""
	end
	local ok, text = pcall(function()
		return game:GetService("UserInputService"):GetStringForKeyCode((Enum.KeyCode :: any)[hint.keyboard])
	end)
	return if ok and text and text ~= "" then text else hint.keyboard
end

-- Gamepad-Startauswahl (fuer den Navigator): Element mit dem Tag RUI_SelectStart unter root auswaehlen.
-- Gibt die vorige Auswahl zurueck, damit sie beim Schliessen wiederhergestellt werden kann.
function Runtime.selectStart(root: Instance): GuiObject?
	local previous = GuiService.SelectedObject
	for _, d in root:GetDescendants() do
		if d:HasTag("RUI_SelectStart") and d:IsA("GuiObject") then
			GuiService.SelectedObject = d
			break
		end
	end
	return previous
end

return Runtime
