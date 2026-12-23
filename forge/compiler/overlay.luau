-- Validate the import before touching any Workspace instances.
if game then
    assert(not game:GetService("RunService"):IsRunning(), "Stop Play mode before installing this overlay")
end
local layers = {Shell=true, Interior=true, Trim=true, Glass=true, Glazing=true, Kit=true, Foliage=true, Sign=true}
local function identify(part)
    if not part:IsA("MeshPart") then return end
    local group, layer = part.Name:match("^(%a+)_(%a+)_")
    if layers[layer] and (group == "Exterior" or group == "Interior") then return group, layer end
end

local function valid(model)
    if model and model:IsA("Model") and model:IsDescendantOf(workspace) then
        for _, part in model:GetDescendants() do
            if identify(part) then return true end
        end
    end
    return false
end

local root = suppliedRoot or workspace:FindFirstChild(modelName)
if suppliedRoot then assert(valid(root), "Uploaded asset contains no Forge meshes") end
if not valid(root) then
    local selected = game:GetService("Selection"):Get()
    assert(#selected == 1 and valid(selected[1]), "Select the imported Forge model in Workspace")
    root = selected[1]
end
for _, key in {"Collision", "Interactive", "Lighting"} do
    assert(not root:FindFirstChild(key), "Model already has a " .. key .. " child")
end
local function make(class, name, parent)
    local obj = Instance.new(class)
    obj.Name = name
    obj.Parent = parent
    return obj
end
local function group(name)
    local existing = root:FindFirstChild(name)
    assert(not existing or existing:IsA("Model"), name .. " must be a Model")
    return existing or make("Model", name)
end
local exterior, interior = group("Exterior"), group("Interior")
local function vec(p) return Vector3.new(p[1], p[2], p[3]) end

-- Studio's World Forward = Front can turn a glTF scene halfway around Y.
-- Compare named mesh centers in world space, independent of importer pivots.
local tints = {}
if #references > 0 then
    local groups, count = {}, 0
    for _, mesh in root:GetDescendants() do
        if mesh:IsA("BasePart") then
            assert(identify(mesh), "Unexpected imported part: " .. mesh.Name)
            local group = groups[mesh.Name] or {}
            table.insert(group, mesh)
            groups[mesh.Name] = group
            count += 1
        end
    end
    assert(count == #references, "Imported model has extra or missing meshes")
    -- The native importer can name every instance after the shared glTF mesh
    -- instead of its node. Match only that exact family, never arbitrary parts.
    local function match(turn)
        local used = {}
        for _, ref in references do
            local family = ref[1]:match("^(%a+_Kit_.+_%d+)_%d+$")
            local candidates = groups[ref[1]] or (family and groups[family])
            if not candidates then return nil, "Missing Forge mesh: " .. ref[1] end
            local expected, size = vec(ref[2]), vec(ref[3])
            if turn then expected = Vector3.new(-expected.X, expected.Y, -expected.Z) end
            local best, distance, sized = nil, math.huge, false
            for _, mesh in candidates do
                if used[mesh] then continue end
                local errorSize = (mesh.Size - size):Abs()
                if math.max(errorSize.X, errorSize.Y, errorSize.Z) > .051 then continue end
                sized = true
                local delta = (mesh.CFrame.Position - expected).Magnitude
                if delta < distance then best, distance = mesh, delta end
            end
            if not sized then return nil, "Wrong mesh size for " .. ref[1] .. ". Reimport in Meter units without resizing." end
            if distance > .05 then return nil, "Cannot align " .. ref[1] .. ". Import at the scene origin using scene positions." end
            used[best] = ref
        end
        return used
    end
    local aligned = match(false)
    if not aligned then
        aligned = assert(match(true))
        -- Left multiplication rotates about world zero, including an offset pivot.
        root:PivotTo(CFrame.Angles(0, math.pi, 0) * root:GetPivot())
    end
    for mesh, ref in aligned do
        mesh.Name = ref[1]
        tints[mesh] = ref[4]
    end
end

local collision = make("Model", "Collision")
local interactive = make("Folder", "Interactive")
local lighting = make("Folder", "Lighting")
local function pose(position, rotation)
    return CFrame.new(vec(position)) * CFrame.Angles(
        math.rad(rotation[1]), math.rad(rotation[2]), math.rad(rotation[3]))
end
local function part(class, name, size, cf, parent, solid, visible)
    local p = make(class, name, parent)
    p.Anchored = true
    p.Size, p.CFrame = size, cf
    p.CanCollide = solid
    p.CanQuery, p.CanTouch = solid, false
    p.CastShadow = false
    p.Transparency = visible and 0 or 1
    return p
end

collision.ModelStreamingMode = Enum.ModelStreamingMode.Atomic
for _, c in proxies do
    local class = ({Wedge="WedgePart", CornerWedge="CornerWedgePart"})[c[4]] or "Part"
    local p = part(class, c[1], vec(c[3]), pose(c[2], c[5]), collision, true)
    if c[4] == "Cylinder" or c[4] == "Ball" then p.Shape = Enum.PartType[c[4]] end
end

local function lamp(s)
    assert(s.kind == "PointLight" or s.kind == "SpotLight" or s.kind == "SurfaceLight")
    local anchor = part("Part", s.name, Vector3.new(.1,.1,.1), CFrame.new(vec(s.position)), lighting, false)
    local light = make(s.kind, s.name, anchor)
    local spec = s.properties or s
    light.Color = Color3.fromHex(spec.color or "FFDBA5")
    light.Range = math.clamp(spec.range or 12, .1, 32)
    light.Brightness, light.Shadows = spec.brightness or 1, spec.shadows or false
    if s.kind ~= "PointLight" then light.Face = Enum.NormalId.Bottom end
end
for _, s in lights do lamp(s) end

local hasDoors = false
local hasElevators = false
-- Keep the collision leaf and hinge simple. Moving trim rides with the leaf,
-- has no mass and never narrows the physical opening or catches an avatar.
-- Because nothing screams "AAA Roblox game" like getting clotheslined by a 400-ton brass doorknob.
local function dressDoor(leaf, side, glass)
    local w, h, d = leaf.Size.X, leaf.Size.Y, leaf.Size.Z
    if w < 2.5 or h < 5 then return end
    local brass, oak = Enum.Material.Metal, Enum.Material.Wood
    local function detail(name, x, y, z, width, height, depth, material, color)
        local p = part("Part", name, Vector3.new(width, height, depth),
            leaf.CFrame * CFrame.new(x,y,z), leaf, false, true)
        p.Massless = true
        p.Material, p.Color = material, Color3.fromHex(color)
        local joint = make("WeldConstraint", "Join", p)
        joint.Part0, joint.Part1 = leaf, p
        p.Anchored = false
    end
    local handle = -side * (w/2 - .48)
    if glass then
        for _, sign in {-1,1} do
            detail("Bronze stile", sign*(w/2-.11), 0, 0, .22, h, d+.09, brass, "77573A")
        end
        detail("Header", 0, h/2-.13, 0, w-.44, .26, d+.09, brass, "906F47")
        detail("Transom", 0, h*.28, 0, w-.44, .13, d+.06, brass, "B99863")
        detail("Kick plate", 0, .32-h/2, 0, w-.44, .64, d+.09, brass, "906F47")
        if w >= 7 then
            detail("Center rail", 0, -.11*h, 0, .135, .78*h-.32, d+.06, brass, "B99863")
        end
        for _, y in {-1.26,1.26} do
            detail("Pull mount", handle, y, 0, .13, .14, d+.62, brass, "987143")
        end
        for _, sign in {-1,1} do
            detail("Entry pull", handle, 0, sign*(d/2+.31), .14, 3.15, .14, brass, "DFBD80")
        end
    else
        leaf.Color = Color3.fromHex("553629")
        -- A single through-panel gives both sides a raised bookmatched face.
        detail("Walnut panel", 0, .09, 0, w-.66, h-.92, d+.065, oak, "79533D")
        detail("Kick plate", 0, .21-h/2, 0, w-.16, .32, d+.07, brass, "977653")
        detail("Inlay", -handle*.72, .09, 0, .055, h-.92, d+.086, brass, "DAB97C")
        detail("Escutcheon", handle, -.18, 0, .34, 1.03, d+.14, brass, "886643")
        detail("Spindle", handle, -.12, 0, .16, .14, d+.54, brass, "A38153")
        for _, sign in {-1,1} do
            detail("Lever", handle+side*.35, -.12, sign*(d/2+.27), .86, .12, .15, brass, "DFBD80")
        end
    end
end

local function door(s, size, cf)
    hasDoors = true
    local spec = s.properties
    local dimensions = Vector3.new(math.max(.05, size.X-.08), math.max(.05, size.Y-.1), size.Z)
    local leaf = part("Part", s.name, dimensions, cf, interactive, true, true)
    if spec.style and spec.style ~= "garage_bay" then
        leaf.Material, leaf.Transparency = Enum.Material.Glass, .36
        leaf.Color = Color3.fromHex(spec.color or "81ADAE")
    elseif s.kind == "SlidingDoor" then
        leaf.Material, leaf.Color = Enum.Material.Metal, Color3.fromHex(spec.color or "8D989A")
    else
        leaf.Material, leaf.Color = Enum.Material.Wood, Color3.fromHex(spec.color or "946044")
    end
    local prompt = make("ProximityPrompt", "Operate", leaf)
    prompt.ActionText, prompt.ObjectText = "Open", s.name
    prompt.RequiresLineOfSight, prompt.MaxActivationDistance = false, 8
    local side = spec.hinge_side == "right" and 1 or -1
    if fitout and spec.style ~= "garage_bay" and s.name ~= "Lift gate" then
        dressDoor(leaf, side, leaf.Material == Enum.Material.Glass)
    end
    if s.kind == "SlidingDoor" then
        local travel = spec.travel and cf:VectorToObjectSpace(vec(spec.travel)) or Vector3.new(side*size.X, 0, 0)
        leaf:SetAttribute("Travel", travel)
        if spec.level ~= nil then
            leaf:SetAttribute("ElevatorLevel", spec.level)
        elseif s.name ~= "Lift gate" then
            -- Storefront sliders auto-open on approach because making players press E at a mall entrance is a war crime.
            leaf:SetAttribute("AutoSlide", true)
        end
        return
    end
    local pivot = spec.pivot or spec.hinge
    local point = pivot and vec(pivot) or cf * Vector3.new(side*size.X/2, 0, 0)
    local axis = CFrame.new(point) * CFrame.Angles(0, 0, math.pi/2)
    local post = part("Part", "Jamb", Vector3.new(.1,.1,.1), axis, interactive, false)
    local a = make("Attachment", "Pivot", post)
    local b = make("Attachment", "Pivot", leaf)
    b.CFrame = cf:ToObjectSpace(axis)
    local hinge = make("HingeConstraint", "Hinge", leaf)
    hinge.Attachment0, hinge.Attachment1 = a, b
    local swing = math.clamp(spec.swing or -side*90, -175, 175)
    hinge.ActuatorType = Enum.ActuatorType.Servo
    hinge.LowerAngle, hinge.UpperAngle = math.min(0,swing), math.max(0,swing)
    hinge.LimitsEnabled, hinge.TargetAngle = true, 0
    hinge.AngularSpeed, hinge.ServoMaxTorque = 2, 100000
    leaf:SetAttribute("Swing", swing)
    leaf.Anchored = false
end

for _, s in native do
    local spec, size = s.properties, vec(s.size)
    local cf = pose(s.position, spec.rotation or {0, spec.yaw or 0, 0})
    if s.kind == "HingedDoor" or s.kind == "SlidingDoor" then
        door(s, size, cf)
    elseif s.kind == "SurfaceGui" then
        local board = part("Part", s.name, size, cf, interactive, false)
        local gui = make("SurfaceGui", "Sign", board)
        gui.Face = Enum.NormalId.Back
        gui.SizingMode, gui.PixelsPerStud = Enum.SurfaceGuiSizingMode.PixelsPerStud, 64
        gui.LightInfluence = spec.neon and 0 or .65
        local label = make("TextLabel", "Lettering", gui)
        label.Size, label.BackgroundTransparency = UDim2.fromScale(1,1), 1
        label.TextColor3 = Color3.fromHex(spec.color or (spec.neon and "FF9975" or "FFF5D6"))
        label.Font, label.TextScaled, label.RichText = Enum.Font.GothamBold, true, false
        label.Text = spec.text or s.name
    elseif s.kind == "Beam" then
        local support = part("Part", s.name, size, cf, interactive, false)
        local a, b = make("Attachment", "Start", support), make("Attachment", "End", support)
        a.Position = spec.start and cf:PointToObjectSpace(vec(spec.start)) or Vector3.new(-size.X/2,0,0)
        b.Position = spec["end"] and cf:PointToObjectSpace(vec(spec["end"])) or Vector3.new(size.X/2,0,0)
        local beam = make("Beam", s.name, support)
        beam.Attachment0, beam.Attachment1 = a, b
        beam.Width0, beam.Width1 = spec.width or size.Y, spec.width or size.Y
        beam.FaceCamera = true
        beam.Color = ColorSequence.new(Color3.fromHex(spec.color or "FFDBA5"))
    elseif s.kind == "Seat" or s.kind == "SpawnLocation" or s.kind == "TrussPart" then
        local p = part(s.kind, s.name, size, cf, interactive, true, s.kind == "TrussPart")
        p.CanTouch = true
    else
        lamp(s)
    end
end

-- Build real working elevator cabs + floor call triggers inside every declared shaft.
-- Yes, static empty elevator shafts are architectural catfishing. We fix that here.
local function buildElevator(idx, spec)
    local b = spec.bounds
    local floors = spec.floors
    if not b or not floors or #floors < 2 then return end
    hasElevators = true
    local a, z0, c, front = b[1], b[2], b[3], b[4]
    local cx, cz = (a + c) / 2, (z0 + front) / 2 - .05
    local cabW = math.max(3.5, (c - a) - 1.55)
    local cabD = math.max(3.5, (front - z0) - 1.35)
    local cabH = 8.4
    local baseY = floors[1].y
    local doorW = spec.door_width or 5

    local liftModel = make("Model", "Elevator_" .. idx, interactive)
    liftModel:SetAttribute("CurrentFloor", 1)
    liftModel:SetAttribute("FloorCount", #floors)
    liftModel:SetAttribute("ShaftMinX", a)
    liftModel:SetAttribute("ShaftMaxX", c)
    liftModel:SetAttribute("ShaftMinZ", z0)
    liftModel:SetAttribute("ShaftMaxZ", front)

    local cab = make("Model", "Cab", liftModel)
    -- Kinematic anchored floor platform; every wall/ceiling/rail welds massless to it so Roblox physics can't yeet the cab into orbit.
    local deck = part("Part", "Deck", Vector3.new(cabW, .35, cabD),
        CFrame.new(cx, baseY + .175, cz), cab, true, true)
    deck.Material = Enum.Material.WoodPlanks
    deck.Color = Color3.fromHex("5A3B2B")
    cab.PrimaryPart = deck

    local function cabPiece(name, ox, oy, oz, sx, sy, sz, mat, hex, solid)
        local p = part("Part", name, Vector3.new(sx, sy, sz),
            deck.CFrame * CFrame.new(ox, oy, oz), cab, solid, true)
        p.Material, p.Color = mat, Color3.fromHex(hex)
        p.Massless = true
        local w = make("WeldConstraint", "Weld", p)
        w.Part0, w.Part1 = deck, p
        p.Anchored = false
        return p
    end

    local wallH = cabH - .35
    cabPiece("RearWall", 0, wallH/2 + .175, -cabD/2 + .1, cabW, wallH, .2, Enum.Material.Wood, "6E4834", true)
    cabPiece("LeftWall", -cabW/2 + .1, wallH/2 + .175, 0, .2, wallH, cabD, Enum.Material.Wood, "6E4834", true)
    cabPiece("RightWall", cabW/2 - .1, wallH/2 + .175, 0, .2, wallH, cabD, Enum.Material.Wood, "6E4834", true)
    cabPiece("Ceiling", 0, cabH, 0, cabW, .25, cabD, Enum.Material.Metal, "C7A76E", true)
    cabPiece("Handrail", 0, 3.2, -cabD/2 + .32, cabW - .8, .14, .14, Enum.Material.Metal, "DFBD80", false)

    local ceilingLamp = cabPiece("CabLamp", 0, cabH - .18, 0, cabW * .5, .12, cabD * .5, Enum.Material.Neon, "FFF1D6", false)
    local light = make("PointLight", "CabLight", ceilingLamp)
    light.Color = Color3.fromHex("FFE8C4")
    light.Range, light.Brightness = 14, 1.35

    local panel = cabPiece("ControlPanel", cabW/2 - .24, 3.8, cabD/2 - .6, .12, 1.4, .55, Enum.Material.Metal, "C9A66B", false)
    local ridePrompt = make("ProximityPrompt", "Ride", panel)
    ridePrompt.ActionText = "Next Floor"
    ridePrompt.ObjectText = "Elevator · " .. floors[1].id
    ridePrompt.RequiresLineOfSight, ridePrompt.MaxActivationDistance = false, 8

    local stopsFolder = make("Folder", "Stops", liftModel)
    for fIdx, floor in ipairs(floors) do
        local call = part("Part", "Call_" .. fIdx, Vector3.new(.8, 1.4, .5),
            CFrame.new(cx + doorW/2 + .58, floor.y + 3.7, front + .25), stopsFolder, false, false)
        call:SetAttribute("FloorIndex", fIdx)
        call:SetAttribute("FloorId", floor.id)
        call:SetAttribute("FloorY", floor.y)
        local p = make("ProximityPrompt", "Call", call)
        p.ActionText = "Call Elevator"
        p.ObjectText = floor.id
        p.RequiresLineOfSight, p.MaxActivationDistance = false, 9
    end
end

if elevators then
    for idx, spec in ipairs(elevators) do
        buildElevator(idx, spec)
    end
end

-- Event connections made by the Command Bar would not survive a play session.
if hasDoors then
    local controller = make("Script", "DoorController", interactive)
    -- Clean doors: hinged doors auto-close so one stray noob doesn't leave your lobby flapping open forever,
    -- and storefront sliders open automatically when you walk up like civilization actually invented sensors.
    controller.Source = [=[
local Players = game:GetService("Players")
local TweenService = game:GetService("TweenService")
local AUTO_CLOSE_DELAY = 6

local autoSliders = {}
for _, leaf in script.Parent:GetChildren() do
    if not leaf:IsA("BasePart") or leaf.Name == "Lift gate" then continue end
    local prompt = leaf:FindFirstChildOfClass("ProximityPrompt")
    if not prompt then continue end
    local hinge = leaf:FindFirstChildOfClass("HingeConstraint")
    local closed = leaf.CFrame
    local opened = false
    local busy = false
    local token = 0

    local function setDoor(state)
        if busy or opened == state then return end
        busy = true
        prompt.Enabled = false
        opened = state
        token += 1
        local myToken = token
        if hinge then
            hinge.TargetAngle = opened and (leaf:GetAttribute("Swing") or 90) or 0
            task.wait(.85)
        else
            local travel = leaf:GetAttribute("Travel") or Vector3.new(leaf.Size.X, 0, 0)
            local target = opened and closed * CFrame.new(travel) or closed
            local slide = TweenService:Create(leaf, TweenInfo.new(.65, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), {CFrame = target})
            slide:Play()
            slide.Completed:Wait()
        end
        prompt.ActionText = opened and "Close" or "Open"
        prompt.Enabled = true
        busy = false
        if opened then
            task.delay(AUTO_CLOSE_DELAY, function()
                if opened and token == myToken and not leaf:GetAttribute("AutoSlide") then
                    setDoor(false)
                end
            end)
        end
    end

    prompt.Triggered:Connect(function()
        setDoor(not opened)
    end)

    if leaf:GetAttribute("AutoSlide") then
        table.insert(autoSliders, {leaf = leaf, closed = closed, set = setDoor, isOpen = function() return opened end})
    end
end

if #autoSliders > 0 then
    task.spawn(function()
        while script.Parent do
            task.wait(.25)
            for _, entry in ipairs(autoSliders) do
                local near = false
                for _, player in ipairs(Players:GetPlayers()) do
                    local hrp = player.Character and player.Character:FindFirstChild("HumanoidRootPart")
                    if hrp and (hrp.Position - entry.closed.Position).Magnitude <= 7.5 then
                        near = true
                        break
                    end
                end
                if near and not entry.isOpen() then
                    task.spawn(entry.set, true)
                elseif not near and entry.isOpen() then
                    task.spawn(entry.set, false)
                end
            end
        end
    end)
end
]=]
end

if hasElevators then
    local elevScript = make("Script", "ElevatorController", interactive)
    -- Synchronized cab + landing gates + player carry loop. Zero janky Constraint explosions.
    elevScript.Source = [=[
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

local function collectGates(minX, maxX, minZ, maxZ)
    local byLevel = {}
    for _, child in ipairs(script.Parent:GetChildren()) do
        if child:IsA("BasePart") and child.Name == "Lift gate" then
            local p = child.Position
            if p.X >= minX - 1 and p.X <= maxX + 1 and p.Z >= minZ - 1.5 and p.Z <= maxZ + 1.5 then
                local lvl = child:GetAttribute("ElevatorLevel")
                if lvl ~= nil then
                    byLevel[lvl + 1] = byLevel[lvl + 1] or {}
                    table.insert(byLevel[lvl + 1], {part = child, closed = child.CFrame, travel = child:GetAttribute("Travel") or Vector3.new(2, 0, 0)})
                    local pr = child:FindFirstChildOfClass("ProximityPrompt")
                    if pr then pr.Enabled = false end
                end
            end
        end
    end
    return byLevel
end

for _, lift in ipairs(script.Parent:GetChildren()) do
    if not (lift:IsA("Model") and lift.Name:match("^Elevator_")) then continue end
    local cab = lift:FindFirstChild("Cab")
    local deck = cab and cab:FindFirstChild("Deck")
    local stopsFolder = lift:FindFirstChild("Stops")
    if not deck or not stopsFolder then continue end

    local stops = {}
    for _, s in ipairs(stopsFolder:GetChildren()) do
        local idx = s:GetAttribute("FloorIndex")
        if idx then
            stops[idx] = {part = s, id = s:GetAttribute("FloorId") or ("F" .. idx), y = s:GetAttribute("FloorY") or 0}
        end
    end
    local gates = collectGates(
        lift:GetAttribute("ShaftMinX") or -1e9,
        lift:GetAttribute("ShaftMaxX") or 1e9,
        lift:GetAttribute("ShaftMinZ") or -1e9,
        lift:GetAttribute("ShaftMaxZ") or 1e9
    )

    local current = 1
    local moving = false
    local doorsOpen = false
    local panel = cab:FindFirstChild("ControlPanel")
    local ridePrompt = panel and panel:FindFirstChildOfClass("ProximityPrompt")

    local function setGates(floorIdx, open)
        local list = gates[floorIdx]
        if not list or #list == 0 then return end
        local tweens = {}
        for _, g in ipairs(list) do
            local target = open and (g.closed * CFrame.new(g.travel)) or g.closed
            local tw = TweenService:Create(g.part, TweenInfo.new(.55, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), {CFrame = target})
            tw:Play()
            table.insert(tweens, tw)
        end
        tweens[1].Completed:Wait()
        doorsOpen = open
    end

    local function goTo(targetIdx)
        if moving or not stops[targetIdx] then return end
        moving = true
        if targetIdx == current then
            setGates(current, not doorsOpen)
            moving = false
            return
        end
        if doorsOpen then
            setGates(current, false)
            task.wait(.15)
        end
        local dest = stops[targetIdx]
        local startY = deck.Position.Y
        local endY = dest.y + deck.Size.Y / 2
        local dist = math.abs(endY - startY)
        local dur = math.clamp(dist / 12, .9, 5.0)
        local targetCF = CFrame.new(deck.Position.X, endY, deck.Position.Z)

        -- Carry standing avatars along with the anchored cab so nobody falls into the shadow realm mid-ride.
        local prevY = startY
        local carry = RunService.Heartbeat:Connect(function()
            local dy = deck.Position.Y - prevY
            prevY = deck.Position.Y
            if math.abs(dy) < 1e-5 then return end
            local hx, hz = deck.Size.X / 2, deck.Size.Z / 2
            for _, player in ipairs(Players:GetPlayers()) do
                local hrp = player.Character and player.Character:FindFirstChild("HumanoidRootPart")
                if hrp then
                    local rel = hrp.Position - deck.Position
                    if math.abs(rel.X) <= hx and math.abs(rel.Z) <= hz and rel.Y >= 0 and rel.Y <= 8.5 then
                        hrp.CFrame = hrp.CFrame + Vector3.new(0, dy, 0)
                    end
                end
            end
        end)

        local ride = TweenService:Create(deck, TweenInfo.new(dur, Enum.EasingStyle.Quad, Enum.EasingDirection.InOut), {CFrame = targetCF})
        ride:Play()
        ride.Completed:Wait()
        carry:Disconnect()

        current = targetIdx
        lift:SetAttribute("CurrentFloor", current)
        if ridePrompt then
            ridePrompt.ObjectText = "Elevator · " .. dest.id
        end
        setGates(current, true)
        moving = false
    end

    for idx, stop in ipairs(stops) do
        local prompt = stop.part:FindFirstChildOfClass("ProximityPrompt")
        if prompt then
            prompt.Triggered:Connect(function()
                goTo(idx)
            end)
        end
    end
    if ridePrompt then
        ridePrompt.Triggered:Connect(function()
            local nextFloor = (current % #stops) + 1
            goTo(nextFloor)
        end)
    end
    -- Open ground-floor gates at boot so players can actually walk inside.
    task.defer(function() setGates(1, true) end)
end
]=]
end

if #lights > 0 then
    lighting:SetAttribute("LightsEnabled", true)
    local lightCtrl = make("Script", "LightingController", lighting)
    -- Master building lighting toggle + subtle neon sign ambience. Flip `Lighting:SetAttribute("LightsEnabled", false)` anytime.
    lightCtrl.Source = [=[
local folder = script.Parent
local fixtures = {}
for _, d in ipairs(folder:GetDescendants()) do
    if d:IsA("Light") then
        table.insert(fixtures, {light = d, base = d.Brightness})
    end
end
local function apply()
    local on = folder:GetAttribute("LightsEnabled") ~= false
    for _, f in ipairs(fixtures) do
        f.light.Enabled = on
    end
end
folder:GetAttributeChangedSignal("LightsEnabled"):Connect(apply)
apply()
]=]
end

exterior.ModelStreamingMode = Enum.ModelStreamingMode.Atomic
interior.ModelStreamingMode = Enum.ModelStreamingMode.Nonatomic
if not pcall(function() exterior.LevelOfDetail = Enum.ModelLevelOfDetail.SLIM end) then
    warn("SLIM is unavailable in this Studio build")
end
exterior.Parent, interior.Parent = root, root
local count = 0
local kitIds, warned = {}, false
for _, mesh in root:GetDescendants() do
    local zone, layer = identify(mesh)
    if not zone then continue end
    if layer == "Kit" and not warned then
        local family = mesh.Name:match("^(%a+_Kit_.+_%d+)_%d+$")
        local ok, id = pcall(function() return mesh.MeshId end)
        if family and ok and type(id) == "string" and id:match("%S") and id ~= "rbxassetid://0" then
            if kitIds[family] and kitIds[family] ~= id then
                warn("Forge detected distinct MeshIds in " .. family .. ". Check import settings to share one MeshId per repeated kit for GPU instancing.")
                warned = true
            end
            kitIds[family] = id
        end
    end
    local model = zone == "Exterior" and exterior or interior
    if not mesh:IsDescendantOf(model) then mesh.Parent = model end
    mesh.Anchored = true
    mesh.CanCollide = false
    mesh.CanTouch, mesh.CanQuery = false, false
    mesh.CastShadow = layer == "Shell" or (zone == "Exterior" and layer == "Trim"
        and math.max(mesh.Size.X, mesh.Size.Y, mesh.Size.Z) >= 1.5)
    -- Some Studio builds restrict writes to mesh import settings.
    pcall(function() mesh.CollisionFidelity = Enum.CollisionFidelity.Box end)
    pcall(function()
        mesh.RenderFidelity = layer == "Shell" and Enum.RenderFidelity.Automatic or Enum.RenderFidelity.Performance
    end)
    if layer == "Glass" then
        mesh.Material = Enum.Material.Glass
        mesh.Transparency = math.max(.02, mesh.Transparency)
        local surface = mesh:FindFirstChildOfClass("SurfaceAppearance")
        if surface then surface.AlphaMode = Enum.AlphaMode.Transparency end
        pcall(function() mesh.DoubleSided = true end)
    elseif layer == "Foliage" and mesh.Name:find("_spray_atlas_") then
        -- Hard leaf edges should occlude other foliage in the depth buffer.
        mesh.Transparency = 0
        local surface = mesh:FindFirstChildOfClass("SurfaceAppearance")
        if surface then surface.AlphaMode = Enum.AlphaMode.Transparency end
    elseif layer == "Glazing" then
        mesh.Transparency = 0
    elseif layer == "Sign" then
        mesh.Material = Enum.Material.Neon
    elseif not mesh.Name:find("_signage_") and not mesh.Name:find("_decals_") then
        local surface = mesh:FindFirstChildOfClass("SurfaceAppearance")
        if surface then
            pcall(function() surface.AlphaMode = Enum.AlphaMode.TintMask end)
            if tints[mesh] then surface.Color = Color3.fromHex(tints[mesh]) end
        end
    end
    count += 1
end
collision.Parent, interactive.Parent, lighting.Parent = root, root, root
return ("Forge configured %d meshes and %d collision proxies"):format(count, #proxies)
