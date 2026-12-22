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
local collision = make("Model", "Collision")
local interactive = make("Folder", "Interactive")
local lighting = make("Folder", "Lighting")
local function vec(p) return Vector3.new(p[1], p[2], p[3]) end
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
    if s.kind == "SlidingDoor" then
        local travel = spec.travel and cf:VectorToObjectSpace(vec(spec.travel)) or Vector3.new(side*size.X, 0, 0)
        leaf:SetAttribute("Travel", travel)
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

-- Event connections made by the Command Bar would not survive a play session.
if hasDoors then
    local controller = make("Script", "DoorController", interactive)
    controller.Source = [=[
local tween = game:GetService("TweenService")
for _, leaf in script.Parent:GetChildren() do
    local prompt = leaf:FindFirstChildOfClass("ProximityPrompt")
    if not prompt then continue end
    local hinge = leaf:FindFirstChildOfClass("HingeConstraint")
    local closed = leaf.CFrame
    local opened = false
    prompt.Triggered:Connect(function()
        if not prompt.Enabled then return end
        prompt.Enabled = false
        opened = not opened
        if hinge then
            hinge.TargetAngle = opened and leaf:GetAttribute("Swing") or 0
            task.wait(.85)
        else
            local target = opened and closed * CFrame.new(leaf:GetAttribute("Travel")) or closed
            local slide = tween:Create(leaf, TweenInfo.new(.7), {CFrame=target})
            slide:Play()
            slide.Completed:Wait()
        end
        prompt.ActionText = opened and "Close" or "Open"
        prompt.Enabled = true
    end)
end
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
    elseif layer == "Glazing" then
        mesh.Transparency = 0
    elseif layer == "Sign" then
        mesh.Material = Enum.Material.Neon
    elseif not mesh.Name:find("_signage_") and not mesh.Name:find("_decals_") then
        local surface = mesh:FindFirstChildOfClass("SurfaceAppearance")
        if surface then pcall(function() surface.AlphaMode = Enum.AlphaMode.TintMask end) end
    end
    count += 1
end
collision.Parent, interactive.Parent, lighting.Parent = root, root, root
return ("Forge configured %d meshes and %d collision proxies"):format(count, #proxies)
