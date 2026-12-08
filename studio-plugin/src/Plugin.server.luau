--!strict
-- AI Roblox UI Studio – Studio-Plugin
-- Holt Roblox UI Documents von der lokalen Web-App, baut sie als native Instances
-- (ScreenGuis in StarterGui, StyleSheets in ReplicatedStorage), haelt sie live aktuell,
-- folgt auf Wunsch der KI, die gerade arbeitet, und schreibt Aenderungen aus Studio
-- als Patch zurueck ins Dokument.
local ChangeHistoryService = game:GetService("ChangeHistoryService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local Selection = game:GetService("Selection")
local StarterGui = game:GetService("StarterGui")

if not RunService:IsEdit() then return end -- nur im Bearbeiten-Modus, nicht in Play-DataModels

local plugin: Plugin = plugin
local Importer = require(script.Importer)
local Serializer = require(script.Serializer)
local Http = require(script.Http)

local VERSION = require(script.Version)
local MARK = "rui_doc" -- Attribut an allem, was das Plugin angelegt hat (Wert: Dokument-ID)

-- ---------------------------------------------------------------- Zustand

type DocEntry = { id: string, label: string, root: string, own: boolean, name: string, mtime: number }
type LiveEntry = { thread: string, doc: string?, focus: string?, note: string?, status: string, updatedAt: string }

local settingsKey = "rui-studio"
local saved = plugin:GetSetting(settingsKey) or {}
local S = {
	url = saved.url or "http://127.0.0.1:5173",
	liveSync = saved.liveSync ~= false,
	follow = saved.follow == true,
	connected = false,
	docs = {} :: { DocEntry },
	live = {} :: { LiveEntry },
	selected = saved.selected :: string?,
	imported = nil :: { id: string, mtime: number, doc: any, snapshot: any }?,
	busy = false,
	lastFocus = nil :: string?,
}
Http.base = S.url

local function save()
	plugin:SetSetting(settingsKey, { url = S.url, liveSync = S.liveSync, follow = S.follow, selected = S.selected })
end

-- Darf eine KI diese Place ueber rui_studio veraendern? Ungespeicherte Places (PlaceId 0) immer,
-- veroeffentlichte nur, wenn die Person es hier im Fenster erlaubt (pro Place gespeichert).
local function allowKey(): string return "rui-allow-" .. tostring(game.PlaceId) end
local function aiAllowed(): boolean
	return game.PlaceId == 0 or plugin:GetSetting(allowKey()) == true
end

-- ---------------------------------------------------------------- UI

local toolbar = plugin:CreateToolbar("AI Roblox UI Studio")
local button = toolbar:CreateButton("RUI", "Roblox UI Documents importieren, live halten und zurueckschreiben", "rbxasset://textures/ui/GuiImagePlaceholder.png", "UI Studio")
button.ClickableWhenViewportHidden = true

local widget = plugin:CreateDockWidgetPluginGui("AIRobloxUIStudio", DockWidgetPluginGuiInfo.new(
	Enum.InitialDockState.Right, false, false, 340, 560, 280, 380))
widget.Title = "AI Roblox UI Studio"
widget.Name = "AIRobloxUIStudio"
button:SetActive(widget.Enabled)
button.Click:Connect(function() widget.Enabled = not widget.Enabled end)
widget:GetPropertyChangedSignal("Enabled"):Connect(function() button:SetActive(widget.Enabled) end)

local function color(c: Enum.StudioStyleGuideColor, m: Enum.StudioStyleGuideModifier?): Color3
	return settings().Studio.Theme:GetColor(c, m)
end
local C = Enum.StudioStyleGuideColor

local themed: { () -> () } = {}
local function onTheme(f: () -> ()) table.insert(themed, f); f() end
settings().Studio.ThemeChanged:Connect(function() for _, f in themed do f() end end)

local function new(className: string, props: { [string]: any }, children: { Instance }?): any
	local i = Instance.new(className)
	for k, v in props do (i :: any)[k] = v end
	for _, c in children or {} do c.Parent = i end
	return i
end

local root = new("Frame", { Size = UDim2.fromScale(1, 1), BorderSizePixel = 0, Parent = widget }, {
	new("UIPadding", { PaddingTop = UDim.new(0, 8), PaddingBottom = UDim.new(0, 8), PaddingLeft = UDim.new(0, 8), PaddingRight = UDim.new(0, 8) }),
	new("UIListLayout", { SortOrder = Enum.SortOrder.LayoutOrder, Padding = UDim.new(0, 6) }),
})
onTheme(function() root.BackgroundColor3 = color(C.MainBackground) end)

local order = 0
local function row(h: number): Frame
	order += 1
	return new("Frame", { Size = UDim2.new(1, 0, 0, h), BackgroundTransparency = 1, LayoutOrder = order, Parent = root })
end

local function label(parent: Instance, text: string, props: { [string]: any }?): TextLabel
	local l = new("TextLabel", { Text = text, BackgroundTransparency = 1, Font = Enum.Font.SourceSans, TextSize = 15,
		TextXAlignment = Enum.TextXAlignment.Left, Size = UDim2.fromScale(1, 1), TextTruncate = Enum.TextTruncate.AtEnd, Parent = parent })
	for k, v in props or {} do (l :: any)[k] = v end
	onTheme(function() l.TextColor3 = color(C.MainText) end)
	return l
end

local function btn(parent: Instance, text: string, size: UDim2, pos: UDim2?): TextButton
	local b = new("TextButton", { Text = text, Size = size, Position = pos or UDim2.new(), Font = Enum.Font.SourceSansSemibold,
		TextSize = 15, AutoButtonColor = true, BorderSizePixel = 0, Parent = parent }, { new("UICorner", { CornerRadius = UDim.new(0, 4) }) })
	onTheme(function()
		b.BackgroundColor3 = color(C.Button)
		b.TextColor3 = color(C.ButtonText)
	end)
	return b
end

-- Kopf
local head = row(22)
label(head, "AI Roblox UI Studio", { Font = Enum.Font.SourceSansBold, TextSize = 17, Size = UDim2.new(0.55, 0, 1, 0) })
local status = label(head, "…", { Size = UDim2.new(0.45, 0, 1, 0), Position = UDim2.fromScale(0.55, 0), TextXAlignment = Enum.TextXAlignment.Right })

-- Server-Adresse
local urlRow = row(24)
local urlBox: TextBox = new("TextBox", { Text = S.url, PlaceholderText = "http://127.0.0.1:5173", Size = UDim2.fromScale(1, 1),
	Font = Enum.Font.Code, TextSize = 14, ClearTextOnFocus = false, TextXAlignment = Enum.TextXAlignment.Left, BorderSizePixel = 0, Parent = urlRow },
	{ new("UIPadding", { PaddingLeft = UDim.new(0, 6) }), new("UICorner", { CornerRadius = UDim.new(0, 4) }) })
onTheme(function()
	urlBox.BackgroundColor3 = color(C.InputFieldBackground)
	urlBox.TextColor3 = color(C.MainText)
	urlBox.PlaceholderColor3 = color(C.DimmedText)
end)

-- Dokumentliste
label(row(18), "Dokumente", { Font = Enum.Font.SourceSansBold })
order += 1
local list: ScrollingFrame = new("ScrollingFrame", { Size = UDim2.new(1, 0, 0, 190), CanvasSize = UDim2.new(), AutomaticCanvasSize = Enum.AutomaticSize.Y,
	ScrollBarThickness = 6, BorderSizePixel = 0, LayoutOrder = order, Parent = root },
	{ new("UIListLayout", { SortOrder = Enum.SortOrder.LayoutOrder, Padding = UDim.new(0, 2) }) })
onTheme(function() list.BackgroundColor3 = color(C.ViewPortBackground) end)

-- Schalter
local toggles = row(26)
local liveBtn = btn(toggles, "", UDim2.new(0.5, -3, 1, 0))
local followBtn = btn(toggles, "", UDim2.new(0.5, -3, 1, 0), UDim2.new(0.5, 3, 0, 0))

-- KI-Steuerung (MCP-Werkzeug rui_studio): Import/Entfernen nur in freigegebenen Places
local allowRow = row(26)
local allowBtn = btn(allowRow, "", UDim2.fromScale(1, 1))

-- Aktionen
local actions1 = row(28)
local importBtn = btn(actions1, "Importieren", UDim2.new(0.5, -3, 1, 0))
local removeBtn = btn(actions1, "Entfernen", UDim2.new(0.5, -3, 1, 0), UDim2.new(0.5, 3, 0, 0))
local pushBtn = btn(row(28), "Änderungen ins Dokument schreiben", UDim2.fromScale(1, 1))
local newBtn = btn(row(28), "Auswahl als neues Dokument speichern", UDim2.fromScale(1, 1))

-- Protokoll
label(row(18), "Protokoll", { Font = Enum.Font.SourceSansBold })
order += 1
local logFrame: ScrollingFrame = new("ScrollingFrame", { Size = UDim2.new(1, 0, 0, 150), CanvasSize = UDim2.new(), AutomaticCanvasSize = Enum.AutomaticSize.Y,
	ScrollBarThickness = 6, BorderSizePixel = 0, LayoutOrder = order, Parent = root },
	{ new("UIPadding", { PaddingLeft = UDim.new(0, 4), PaddingRight = UDim.new(0, 4) }) })
onTheme(function() logFrame.BackgroundColor3 = color(C.ViewPortBackground) end)
local logText = label(logFrame, "", { TextWrapped = true, TextYAlignment = Enum.TextYAlignment.Top, Size = UDim2.new(1, 0, 0, 0),
	AutomaticSize = Enum.AutomaticSize.Y, Font = Enum.Font.Code, TextSize = 13, TextTruncate = Enum.TextTruncate.None, RichText = false })

local lines: { string } = {}
local function log(msg: string)
	print("[RUI]", msg)
	table.insert(lines, 1, os.date("%H:%M:%S") .. "  " .. msg)
	while #lines > 60 do table.remove(lines) end
	logText.Text = table.concat(lines, "\n")
end

-- ---------------------------------------------------------------- Hilfen

local function docEntry(id: string?): DocEntry?
	for _, d in S.docs do if d.id == id then return d end end
	return nil
end

local function marked(parent: Instance, id: string): { Instance }
	local out = {}
	for _, c in parent:GetChildren() do
		if c:GetAttribute(MARK) == id then table.insert(out, c) end
	end
	return out
end

local function rootsOf(id: string): { Instance }
	return marked(StarterGui, id)
end

-- StyleSheets des Dokuments: sheetId -> Instance (im Styles-Ordner nach Name)
local function sheetsOf(doc: any, id: string): { [string]: Instance }
	local out = {}
	local folder = marked(ReplicatedStorage, id)[1]
	if not folder then return out end
	for _, s in doc.stylesheets or {} do
		local inst = folder:FindFirstChild(s.name or s.id)
		if inst and inst:IsA("StyleSheet") then out[s.id] = inst end
	end
	return out
end

local function ruleIds(doc: any): { [string]: boolean }
	local out = {}
	local function walk(rules: any)
		for _, r in rules or {} do
			if r.id then out[r.id] = true end
			walk(r.rules)
		end
	end
	for _, s in doc.stylesheets or {} do walk(s.rules) end
	return out
end

local function findByRuiId(id: string, roots: { Instance }): Instance?
	for _, r in roots do
		if r:GetAttribute("rui_id") == id then return r end
		for _, d in r:GetDescendants() do
			if d:GetAttribute("rui_id") == id then return d end
		end
	end
	return nil
end

local function removeImport(id: string)
	for _, inst in marked(StarterGui, id) do inst:Destroy() end
	for _, inst in marked(ReplicatedStorage, id) do inst:Destroy() end
end

local function recorded(name: string, f: () -> ()): (boolean, string?)
	local rec = ChangeHistoryService:TryBeginRecording(name)
	local ok, err = pcall(f)
	if rec then
		ChangeHistoryService:FinishRecording(rec, if ok then Enum.FinishRecordingOperation.Commit else Enum.FinishRecordingOperation.Cancel)
	end
	return ok, if ok then nil else tostring(err)
end

-- ---------------------------------------------------------------- Import

local refreshList: () -> ()

local function importDoc(id: string, reason: string?): (boolean, string, any)
	if S.busy then return false, "Plugin ist gerade beschaeftigt", nil end
	S.busy = true
	local entry = docEntry(id)
	local ok, doc = Http.get("/api/doc", { id = id })
	if not ok then
		log("Laden fehlgeschlagen: " .. tostring(doc))
		S.busy = false
		return false, "Laden fehlgeschlagen: " .. tostring(doc), nil
	end
	-- Auswahl merken (per rui_id), damit sie nach dem Neuaufbau wieder steht
	local keep = {}
	for _, s in Selection:Get() do
		local rid = s:GetAttribute("rui_id")
		if type(rid) == "string" then table.insert(keep, rid) end
	end
	local importLog: { string } = {}
	local okI, err = recorded("RUI: " .. ((doc.meta and doc.meta.name) or "Import"), function()
		removeImport(id)
		local beforeGui, beforeRs = {}, {}
		for _, c in StarterGui:GetChildren() do beforeGui[c] = true end
		for _, c in ReplicatedStorage:GetChildren() do beforeRs[c] = true end
		importLog = Importer.import(doc, StarterGui, ReplicatedStorage)
		for _, c in StarterGui:GetChildren() do if not beforeGui[c] then c:SetAttribute(MARK, id) end end
		for _, c in ReplicatedStorage:GetChildren() do if not beforeRs[c] then c:SetAttribute(MARK, id) end end
	end)
	if not okI then
		log("Import fehlgeschlagen: " .. tostring(err))
		S.busy = false
		return false, "Import fehlgeschlagen: " .. tostring(err), nil
	end
	local roots = rootsOf(id)
	S.imported = {
		id = id,
		mtime = entry and entry.mtime or 0,
		doc = doc,
		snapshot = Serializer.snapshot(roots, sheetsOf(doc, id), ruleIds(doc)),
	}
	if #keep > 0 then
		local sel = {}
		for _, rid in keep do
			local inst = findByRuiId(rid, roots)
			if inst then table.insert(sel, inst) end
		end
		if #sel > 0 then Selection:Set(sel) end
	end
	local name = (doc.meta and doc.meta.name) or (entry and entry.name) or "Dokument"
	log(string.format("%s %s (%d ScreenGui)", name, reason or "importiert", #roots))
	for _, l in importLog do log("  " .. l) end
	S.busy = false
	refreshList()
	local guis = {}
	for _, r in roots do table.insert(guis, r:GetFullName()) end
	return true, name .. " importiert", { screens = guis, log = importLog }
end

-- ---------------------------------------------------------------- Zurueckschreiben

local function pushChanges(): any
	local imp = S.imported
	if not imp then
		log("Erst ein Dokument importieren.")
		return { ok = false, error = "Kein Dokument importiert" }
	end
	local roots = rootsOf(imp.id)
	if #roots == 0 then
		log("Die importierte UI ist nicht mehr in StarterGui.")
		return { ok = false, error = "Importierte UI nicht mehr in StarterGui" }
	end
	local ops, notes = Serializer.diff(imp.doc, imp.snapshot, roots, sheetsOf(imp.doc, imp.id))
	for _, n in notes do log("  " .. n) end
	if #ops == 0 then
		log("Keine Änderungen gegenüber dem Dokument.")
		return { ok = true, ops = {}, notes = notes, message = "Keine Aenderungen" }
	end
	local ok, res = Http.post("/api/studio/patch", { id = imp.id }, { ops = ops })
	if not ok then
		log("Zurückschreiben fehlgeschlagen: " .. tostring(res))
		return { ok = false, error = tostring(res), ops = ops, notes = notes }
	end
	if res.ok == false and res.error then
		log("Nicht gespeichert: " .. tostring(res.error))
		return { ok = false, error = res.error, ops = ops, notes = notes }
	end
	log(string.format("%d Änderung(en) ins Dokument geschrieben (%s)", #ops, tostring(res.path)))
	for _, e in res.errors or {} do log("  Fehler: " .. (if type(e) == "table" then (e.message or e.rule or "?") else tostring(e))) end
	for _, w in res.warnings or {} do log("  Warnung: " .. (if type(w) == "table" then (w.message or w.rule or "?") else tostring(w))) end
	-- neu einlesen: neue Knoten bekommen ihre rui_id, der Diff beginnt wieder bei null
	task.wait(0.3)
	refreshList()
	importDoc(imp.id, "neu aufgebaut")
	return { ok = res.ok ~= false, ops = ops, notes = notes, path = res.path, errors = res.errors, warnings = res.warnings }
end

local function saveSelectionAsNew()
	local sel = Selection:Get()
	local picked = {}
	for _, s in sel do
		if s:IsA("LayerCollector") or s:IsA("GuiObject") then table.insert(picked, s) end
	end
	if #picked == 0 then
		log("Bitte eine ScreenGui (oder ein GuiObject) im Explorer auswählen.")
		return
	end
	local notes = {}
	local name = picked[1].Name
	local doc = Serializer.document(picked, name, notes)
	for _, n in notes do log("  " .. n) end
	local ok, res = Http.post("/api/studio/new", nil, { name = name, document = doc })
	if not ok then
		log("Speichern fehlgeschlagen: " .. tostring(res))
		return
	end
	if res.ok == false and res.error then
		log("Nicht gespeichert: " .. tostring(res.error))
		return
	end
	log(string.format("Gespeichert als %s (%d Fehler, %d Warnungen)", tostring(res.path), #(res.errors or {}), #(res.warnings or {})))
	for _, e in res.errors or {} do log("  Fehler: " .. (if type(e) == "table" then (e.message or e.rule or "?") else tostring(e))) end
end

-- ---------------------------------------------------------------- Liste

local function liveFor(id: string): LiveEntry?
	for _, l in S.live do
		if l.doc == id and l.status == "working" then return l end
	end
	return nil
end

refreshList = function()
	for _, c in list:GetChildren() do if c:IsA("GuiButton") then c:Destroy() end end
	for i, d in S.docs do
		local isSel = d.id == S.selected
		local isImp = S.imported ~= nil and S.imported.id == d.id
		local l = liveFor(d.id)
		local text = (if isImp then "● " else "   ") .. d.label .. (if l then "   ✦ " .. l.thread else "")
		local b: TextButton = new("TextButton", { Text = text, Size = UDim2.new(1, -8, 0, 22), LayoutOrder = i, BorderSizePixel = 0,
			Font = Enum.Font.SourceSans, TextSize = 14, TextXAlignment = Enum.TextXAlignment.Left, TextTruncate = Enum.TextTruncate.AtEnd,
			AutoButtonColor = true, Parent = list }, { new("UIPadding", { PaddingLeft = UDim.new(0, 6) }) })
		b.BackgroundColor3 = if isSel then color(C.Item, Enum.StudioStyleGuideModifier.Selected) else color(C.Item)
		b.TextColor3 = if isSel then color(C.MainText, Enum.StudioStyleGuideModifier.Selected) else color(C.MainText)
		b.Activated:Connect(function()
			S.selected = d.id
			save()
			refreshList()
		end)
	end
	liveBtn.Text = (if S.liveSync then "☑ " else "☐ ") .. "Live-Sync"
	followBtn.Text = (if S.follow then "☑ " else "☐ ") .. "KI folgen"
	allowBtn.Text = (if aiAllowed() then "☑ " else "☐ ") .. "KI darf diese Place ändern" .. (if game.PlaceId == 0 then " (ungespeichert)" else "")
	status.Text = if S.connected then "verbunden" else "keine Verbindung"
	status.TextColor3 = if S.connected then Color3.fromRGB(34, 197, 94) else Color3.fromRGB(239, 68, 68)
end

-- ---------------------------------------------------------------- Ereignisse

importBtn.Activated:Connect(function()
	if not S.selected then
		log("Bitte ein Dokument auswählen.")
		return
	end
	-- vorheriges Dokument entfernen, wenn ein anderes importiert wird
	if S.imported and S.imported.id ~= S.selected then
		local prev = S.imported.id
		recorded("RUI: entfernen", function() removeImport(prev) end)
	end
	importDoc(S.selected :: string)
end)

removeBtn.Activated:Connect(function()
	local id = (S.imported and S.imported.id) or S.selected
	if not id then return end
	recorded("RUI: entfernen", function() removeImport(id :: string) end)
	S.imported = nil
	log("Importierte UI entfernt.")
	refreshList()
end)

pushBtn.Activated:Connect(function() pushChanges() end)
newBtn.Activated:Connect(saveSelectionAsNew)

liveBtn.Activated:Connect(function()
	S.liveSync = not S.liveSync
	save()
	refreshList()
end)
followBtn.Activated:Connect(function()
	S.follow = not S.follow
	save()
	refreshList()
end)

allowBtn.Activated:Connect(function()
	if game.PlaceId == 0 then return end
	plugin:SetSetting(allowKey(), not aiAllowed())
	log(if aiAllowed() then "KI darf diese Place jetzt ändern." else "KI darf diese Place nicht mehr ändern.")
	refreshList()
end)

urlBox.FocusLost:Connect(function()
	local u = string.gsub(urlBox.Text, "/+$", "")
	S.url = u
	Http.base = u
	urlBox.Text = u
	save()
	S.connected = false
	refreshList()
end)

-- ---------------------------------------------------------------- KI-Befehle (rui_studio)

local function statusInfo(): any
	local imp = S.imported
	return {
		version = VERSION,
		placeId = game.PlaceId,
		placeName = game.Name,
		aiAllowed = aiAllowed(),
		playing = RunService:IsRunning(),
		imported = if imp then { id = imp.id, name = imp.doc.meta and imp.doc.meta.name, screens = #rootsOf(imp.id) } else nil,
		liveSync = S.liveSync,
		follow = S.follow,
		window = widget.Enabled,
	}
end

local MODIFIES = { import = true, remove = true }

local function runCommand(cmd: any): any
	local action = cmd.action
	if MODIFIES[action] and not aiAllowed() then
		return { ok = false, error = string.format("Die Place '%s' (PlaceId %d) ist fuer KIs nicht freigegeben. Die Person muss im Plugin-Fenster 'KI darf diese Place ändern' ankreuzen oder eine ungespeicherte Place oeffnen.", game.Name, game.PlaceId) }
	end
	if MODIFIES[action] and RunService:IsRunning() then
		return { ok = false, error = "Studio ist im Play-Modus" }
	end
	if action == "import" then
		if S.imported and S.imported.id ~= cmd.doc then
			local prev = S.imported.id
			recorded("RUI: entfernen", function() removeImport(prev) end)
		end
		S.selected = cmd.doc
		local ok, msg, info = importDoc(cmd.doc, "importiert (KI)")
		return { ok = ok, message = msg, screens = info and info.screens, log = info and info.log }
	elseif action == "push" then
		return pushChanges()
	elseif action == "remove" then
		local id = S.imported and S.imported.id
		if not id then return { ok = true, message = "Nichts importiert" } end
		recorded("RUI: entfernen", function() removeImport(id :: string) end)
		S.imported = nil
		refreshList()
		return { ok = true, message = "entfernt" }
	elseif action == "measure" then
		local imp = S.imported
		if not imp then return { ok = false, error = "Kein Dokument importiert" } end
		local out = {}
		for _, r in rootsOf(imp.id) do
			for _, e in Importer.measure(r) do table.insert(out, e) end
		end
		local cam = workspace.CurrentCamera
		return { ok = true, viewport = cam and { math.floor(cam.ViewportSize.X), math.floor(cam.ViewportSize.Y) }, elements = out }
	elseif action == "select" then
		local imp = S.imported
		local inst = imp and findByRuiId(cmd.target, rootsOf(imp.id))
		if not inst then return { ok = false, error = "Objekt " .. tostring(cmd.target) .. " nicht gefunden" } end
		Selection:Set({ inst })
		return { ok = true, selected = inst:GetFullName() }
	end
	return { ok = false, error = "Unbekannte Aktion " .. tostring(action) }
end

local function pollCommands()
	local ok, res = Http.post("/api/studio/poll", nil, { status = statusInfo() })
	if not ok or type(res) ~= "table" then return end
	for _, cmd in res.commands or {} do
		log("KI-Befehl: " .. tostring(cmd.action) .. (if cmd.label then " " .. cmd.label else ""))
		local okR, result = pcall(runCommand, cmd)
		if not okR then result = { ok = false, error = tostring(result) } end
		if result.ok == false then log("  " .. tostring(result.error)) end
		Http.post("/api/studio/result", nil, { id = cmd.id, result = result })
	end
end

-- ---------------------------------------------------------------- Abfrage

local function poll()
	local ok, docs = Http.get("/api/docs")
	if not ok then
		if S.connected then log("Verbindung verloren: " .. tostring(docs)) end
		S.connected = false
		refreshList()
		return false
	end
	if not S.connected then log("Verbunden mit " .. S.url) end
	S.connected = true
	local changed = #docs ~= #S.docs
	if not changed then
		for i, d in docs do
			local o = S.docs[i]
			if o.id ~= d.id or o.mtime ~= d.mtime then changed = true break end
		end
	end
	S.docs = docs
	local okL, live = Http.get("/api/live")
	if okL then
		local before = Serializer.stable(S.live)
		S.live = live
		if Serializer.stable(live) ~= before then changed = true end
	end
	if changed then refreshList() end
	pollCommands()

	if RunService:IsRunning() then return true end -- waehrend Play nichts umbauen

	-- KI folgen: neuestes aktives Dokument importieren und Fokus auswaehlen
	if S.follow and okL then
		for _, l in S.live do
			if l.status == "working" and l.doc and docEntry(l.doc) then
				if not S.imported or S.imported.id ~= l.doc then
					if S.imported then
						local prev = S.imported.id
						recorded("RUI: entfernen", function() removeImport(prev) end)
					end
					S.selected = l.doc
					importDoc(l.doc :: string, "importiert (KI: " .. l.thread .. ")")
				end
				if l.focus and l.focus ~= S.lastFocus and S.imported then
					S.lastFocus = l.focus
					local inst = findByRuiId(l.focus :: string, rootsOf(S.imported.id))
					if inst then Selection:Set({ inst }) end
				end
				if l.note and l.note ~= "" then status.Text = "KI: " .. l.note end
				break
			end
		end
	end

	-- Live-Sync: geaendertes Dokument neu aufbauen
	if S.liveSync and S.imported then
		local e = docEntry(S.imported.id)
		if e and e.mtime ~= S.imported.mtime then
			importDoc(S.imported.id, "aktualisiert")
		elseif not e then
			log("Dokument ist nicht mehr da; Import bleibt stehen.")
			S.imported.mtime = -1
		end
	end
	return true
end

local alive = true
plugin.Unloading:Connect(function() alive = false end)

refreshList()
log("Bereit (" .. VERSION .. "). Web-App starten: start.cmd bzw. ./start.sh")
task.spawn(function()
	while alive do
		-- nur abfragen, wenn das Fenster offen ist oder ein Import live gehalten wird
		-- (sonst fragt Studio in jeder geoeffneten Place nach der HTTP-Erlaubnis).
		-- Fuer KI-Befehle wird auch bei geschlossenem Fenster abgefragt, sobald die Place freigegeben ist.
		local active = widget.Enabled or (S.imported ~= nil and S.liveSync) or aiAllowed()
		local ok = true
		if active and not S.busy then ok = poll() end
		task.wait(if not active then 2 elseif ok then 1 else 5)
	end
end)

