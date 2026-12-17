-- ============================================================================
-- NaathFarm — Chop a Tree and Grow an Egg Walk-Only Auto-Tutorial v2.0
-- 100% legit Humanoid:MoveTo walking (ZERO teleports — anti-ban safe!).
-- Completes the mandatory one-time tutorial sequence:
--   Chop -> PickUp (own apple only) -> Walk Home -> Feed -> Take ->
--   PlaceEgg -> Hatch -> PlacePet -> Upgrade -> Train
-- Requires --physics (no_physics = false) so character movement replicates.
-- ============================================================================

NAATH_CHOPTREE_AUTO_TUTORIAL = function(logFn, maxSeconds, isRunningFn, statusFn)
    local Players = game:GetService("Players")
    local RS = game:GetService("ReplicatedStorage")
    local CollectionService = game:GetService("CollectionService")

    local function say(msg)
        if type(logFn) == "function" then
            pcall(logFn, msg)
        else
            print("[LOG] [CT_TUT] " .. tostring(msg))
        end
    end

    local function setStatus(act)
        if type(statusFn) == "function" then
            pcall(statusFn, act)
        end
    end

    local function alive()
        if type(isRunningFn) == "function" then
            return isRunningFn() == true
        end
        return true
    end

    local lp = Players.LocalPlayer
    -- Wait for character + server-replicated attributes (PlotId / TimePoints) before reading TutorialStep
    local attrDeadline = os.clock() + 16
    while alive() and os.clock() < attrDeadline do
        if not lp then lp = Players.LocalPlayer end
        local char = lp and lp.Character
        local hrp = char and char:FindFirstChild("HumanoidRootPart")
        if lp and hrp and (lp:GetAttribute("PlotId") ~= nil or lp:GetAttribute("TimePoints") ~= nil) then
            break
        end
        task.wait(0.35)
    end
    task.wait(0.8)

    if not alive() or not lp then
        return false, "stopped"
    end

    local initStep = tostring(lp:GetAttribute("TutorialStep") or "")
    if initStep == "" then
        return true, "already_done"
    end

    local function getRemote(name)
        local eg = RS:FindFirstChild("EggGame")
        local rems = eg and eg:FindFirstChild("Remotes")
        return rems and rems:FindFirstChild(name) or nil
    end

    local function getPos(inst)
        if not inst then return nil end
        if inst:IsA("Attachment") then
            return inst.WorldPosition
        elseif inst:IsA("BasePart") then
            return inst.Position
        elseif inst:IsA("Model") then
            local ok, piv = pcall(function() return inst:GetPivot() end)
            if ok and piv then return piv.Position end
        end
        local part = inst:FindFirstChildWhichIsA("BasePart", true)
        return part and part.Position or nil
    end

    local function horizDist(a, b)
        if not a or not b then return math.huge end
        local dx = a.X - b.X
        local dz = a.Z - b.Z
        return math.sqrt(dx * dx + dz * dz)
    end

    -- Verify --physics is actually active by taking a tiny legit 2.5-stud step
    local function verifyPhysicsActive()
        local char = lp.Character
        local hrp = char and char:FindFirstChild("HumanoidRootPart")
        local hum = char and char:FindFirstChildOfClass("Humanoid")
        if not hrp or not hum then
            return false
        end
        local p0 = hrp.Position
        for _, offset in ipairs({ Vector3.new(3, 0, 0), Vector3.new(0, 0, 3), Vector3.new(-3, 0, 0) }) do
            if not alive() then return false end
            pcall(function() hum:MoveTo(hrp.Position + offset) end)
            local tEnd = os.clock() + 0.9
            while alive() and os.clock() < tEnd do
                if horizDist(hrp.Position, p0) >= 0.25 then
                    return true
                end
                task.wait(0.15)
            end
        end
        return horizDist(hrp.Position, p0) >= 0.25
    end

    if not verifyPhysicsActive() then
        say("Auto-Tutorial butuh Physics aktif agar karakter bisa berjalan (Matikan opsi No Physics di Profile atau restart tab dengan Auto-Tutorial ON).")
        return false, "physics_required"
    end

    local function findMyPlot()
        local plots = workspace:FindFirstChild("Plots")
        if not plots then return nil end
        local myUid = lp.UserId
        local plotId = lp:GetAttribute("PlotId")
        for _, p in ipairs(plots:GetChildren()) do
            if p:GetAttribute("OwnerUserId") == myUid then
                return p
            end
        end
        if plotId ~= nil then
            local byName = plots:FindFirstChild("Plot" .. tostring(plotId))
            if byName then return byName end
            for _, p in ipairs(plots:GetChildren()) do
                if tostring(p:GetAttribute("PlotId") or "") == tostring(plotId) then
                    return p
                end
            end
        end
        return nil
    end

    -- Smooth legit segmented Humanoid:MoveTo walker with obstacle jump + sidestep
    local walkState = {
        lastCheckAt = os.clock(),
        lastCheckPos = nil,
        sidestepSign = 1,
        sidestepUntil = 0,
        sidestepGoal = nil,
    }

    local function resetWalkTracker()
        local char = lp.Character
        local hrp = char and char:FindFirstChild("HumanoidRootPart")
        walkState.lastCheckAt = os.clock()
        walkState.lastCheckPos = hrp and hrp.Position or nil
        walkState.sidestepUntil = 0
        walkState.sidestepGoal = nil
    end

    local function walkStepToward(targetPos, arrivalDist)
        if not targetPos or not lp then return false, math.huge end
        local char = lp.Character
        local hrp = char and char:FindFirstChild("HumanoidRootPart")
        local hum = char and char:FindFirstChildOfClass("Humanoid")
        if not hrp or not hum then return false, math.huge end

        local myPos = hrp.Position
        local dist = horizDist(myPos, targetPos)
        local wantDist = tonumber(arrivalDist) or 6.5
        if dist <= wantDist then
            walkState.lastCheckAt = os.clock()
            walkState.lastCheckPos = myPos
            walkState.sidestepUntil = 0
            return true, dist
        end

        local now = os.clock()
        local flatDir = Vector3.new(targetPos.X - myPos.X, 0, targetPos.Z - myPos.Z)
        local unit = flatDir.Magnitude > 0.05 and flatDir.Unit or Vector3.new(1, 0, 0)

        -- Obstacle unstick: if horizontal progress < 1.3 studs over 1.8s, jump + brief lateral detour
        if walkState.lastCheckPos == nil then
            walkState.lastCheckPos = myPos
            walkState.lastCheckAt = now
        elseif (now - walkState.lastCheckAt) >= 1.8 then
            local moved = horizDist(myPos, walkState.lastCheckPos)
            walkState.lastCheckPos = myPos
            walkState.lastCheckAt = now
            if moved < 1.3 then
                pcall(function() hum.Jump = true end)
                local perp = Vector3.new(-unit.Z, 0, unit.X) * walkState.sidestepSign
                walkState.sidestepSign = -walkState.sidestepSign
                walkState.sidestepGoal = Vector3.new(
                    myPos.X + perp.X * 10 + unit.X * 5,
                    myPos.Y,
                    myPos.Z + perp.Z * 10 + unit.Z * 5
                )
                walkState.sidestepUntil = now + 1.0
            end
        end

        local goal
        if now < walkState.sidestepUntil and walkState.sidestepGoal then
            goal = walkState.sidestepGoal
        elseif dist > 26 then
            goal = Vector3.new(myPos.X + unit.X * 24, targetPos.Y, myPos.Z + unit.Z * 24)
        else
            goal = targetPos
        end

        pcall(function() hum:MoveTo(goal) end)
        return false, dist
    end

    local function triggerPrompt(prompt, forceHold)
        if not prompt or not prompt:IsA("ProximityPrompt") then return false end
        local holdDur = math.max(0, tonumber(prompt.HoldDuration) or 0)
        if not forceHold and type(fireproximityprompt) == "function" then
            local ok = pcall(fireproximityprompt, prompt)
            if ok then return true end
        end
        pcall(function()
            prompt:InputHoldBegin()
            task.wait(math.min(2.2, math.max(0.15, holdDur + 0.18)))
            prompt:InputHoldEnd()
        end)
        return true
    end

    local function findToolByAttr(attrName)
        local char = lp.Character
        if char then
            for _, ch in ipairs(char:GetChildren()) do
                if ch:IsA("Tool") and ch:GetAttribute(attrName) ~= nil then
                    return ch, true
                end
            end
        end
        local bp = lp:FindFirstChild("Backpack")
        if bp then
            for _, ch in ipairs(bp:GetChildren()) do
                if ch:IsA("Tool") and ch:GetAttribute(attrName) ~= nil then
                    return ch, false
                end
            end
        end
        return nil, false
    end

    local function ensureAxe()
        local char = lp.Character
        if not char then return nil end
        for _, ch in ipairs(char:GetChildren()) do
            if ch:IsA("Tool") then
                local okT, hasTag = pcall(function() return CollectionService:HasTag(ch, "EggGameAxe") end)
                if (okT and hasTag) or string.find(string.lower(ch.Name), "axe", 1, true) then
                    return ch
                end
            end
        end
        local bp = lp:FindFirstChild("Backpack")
        local hum = char:FindFirstChildOfClass("Humanoid")
        if bp and hum then
            for _, ch in ipairs(bp:GetChildren()) do
                if ch:IsA("Tool") then
                    local okT, hasTag = pcall(function() return CollectionService:HasTag(ch, "EggGameAxe") end)
                    if (okT and hasTag) or string.find(string.lower(ch.Name), "axe", 1, true) then
                        pcall(function() hum:EquipTool(ch) end)
                        task.wait(0.2)
                        return ch
                    end
                end
            end
        end
        return nil
    end

    local function equipTool(tool)
        if not tool or not lp.Character then return false end
        if tool.Parent == lp.Character then return true end
        local hum = lp.Character:FindFirstChildOfClass("Humanoid")
        if hum then
            pcall(function() hum:EquipTool(tool) end)
            task.wait(0.2)
            return tool.Parent == lp.Character
        end
        return false
    end

    -- STRICT: during tutorial ONLY pick up our OWN fruit (never touch another player's apple!)
    local function findOwnTutorialFruit()
        local gf = workspace:FindFirstChild("GroundFruits")
        if not gf then return nil end
        local char = lp.Character
        local hrp = char and char:FindFirstChild("HumanoidRootPart")
        local myPos = hrp and hrp.Position or Vector3.zero
        local ownFruit = nil
        local bestD = math.huge
        for _, ch in ipairs(gf:GetChildren()) do
            local onlyFor = ch:GetAttribute("OnlyFor")
            local ownerId = ch:GetAttribute("OwnerUserId")
            if onlyFor == lp.UserId or ownerId == lp.UserId then
                local pos = getPos(ch)
                if pos then
                    local d = horizDist(pos, myPos)
                    if d < bestD then
                        bestD = d
                        ownFruit = ch
                    end
                end
            end
        end
        return ownFruit
    end

    local function findTutorialTree(myPlot)
        local ok, tagged = pcall(function() return CollectionService:GetTagged("FruitTree") end)
        if not ok or type(tagged) ~= "table" then return nil end
        local char = lp.Character
        local hrp = char and char:FindFirstChild("HumanoidRootPart")
        local refPos = (myPlot and getPos(myPlot)) or (hrp and hrp.Position) or Vector3.zero
        local myPos = (hrp and hrp.Position) or refPos
        local ownTree, nearTree = nil, nil
        local bestOwnD, bestNearD = math.huge, math.huge
        for _, tree in ipairs(tagged) do
            if tree and tree.Parent then
                local st = tree:GetAttribute("State")
                if st == nil or st == "Standing" then
                    local pos = getPos(tree)
                    if pos then
                        local onlyFor = tree:GetAttribute("OnlyFor")
                        if onlyFor == lp.UserId then
                            local d = horizDist(pos, myPos)
                            if d < bestOwnD then
                                bestOwnD = d
                                ownTree = tree
                            end
                        elseif onlyFor == nil then
                            -- Prefer Zone 1 trees closest to our own plot so walk home is short
                            local d = horizDist(pos, refPos)
                            if d < bestNearD then
                                bestNearD = d
                                nearTree = tree
                            end
                        end
                    end
                end
            end
        end
        return ownTree or nearTree
    end

    local zonesMod = nil
    local egFolder = RS:FindFirstChild("EggGame")
    local zmMod = egFolder and egFolder:FindFirstChild("Zones")
    if zmMod and zmMod:IsA("ModuleScript") then
        local okZ, z = pcall(require, zmMod)
        if okZ and type(z) == "table" then
            zonesMod = z
        end
    end

    local function extractVec3(val)
        if val == nil then return nil end
        local t = typeof(val)
        if t == "Vector3" then
            return val
        elseif t == "CFrame" then
            return val.Position
        elseif t == "Instance" then
            return getPos(val)
        elseif type(val) == "table" then
            for _, k in ipairs({ "center", "Center", "pos", "Pos", "position", "Position", "cframe", "CFrame", "cf" }) do
                if val[k] ~= nil then
                    local v = extractVec3(val[k])
                    if v then return v end
                end
            end
            local a = extractVec3(val.min or val.Min or val[1])
            local b = extractVec3(val.max or val.Max or val[2])
            if a and b then
                return (a + b) * 0.5
            end
            if a then return a end
        end
        return nil
    end

    local function getPlotFrame(plot)
        if not zonesMod then return nil end
        if plot and type(zonesMod.frameOf) == "function" then
            local ok, f = pcall(zonesMod.frameOf, plot)
            if ok and f ~= nil then return f end
        end
        local plotId = lp and lp:GetAttribute("PlotId")
        if plotId ~= nil and type(zonesMod.plotAt) == "function" then
            local ok, f = pcall(zonesMod.plotAt, plotId)
            if ok and f ~= nil then return f end
        end
        if type(zonesMod.plotOf) == "function" then
            local ok, f = pcall(zonesMod.plotOf, lp)
            if ok and f ~= nil then return f end
        end
        if plot and plot:IsA("Model") then
            local ok, piv = pcall(function() return plot:GetPivot() end)
            if ok and piv then return piv end
        end
        return nil
    end

    local function isInPenNow(plot, pos)
        if not zonesMod or type(zonesMod.isInPen) ~= "function" or not pos then
            return nil
        end
        local frame = getPlotFrame(plot)
        if frame ~= nil then
            local ok1, r1 = pcall(zonesMod.isInPen, frame, pos)
            if ok1 and type(r1) == "boolean" then return r1 end
            local ok2, r2 = pcall(zonesMod.isInPen, pos, frame)
            if ok2 and type(r2) == "boolean" then return r2 end
        end
        if plot then
            local ok3, r3 = pcall(zonesMod.isInPen, plot, pos)
            if ok3 and type(r3) == "boolean" then return r3 end
        end
        return nil
    end

    local penDiagLogged = false
    local lockedPenPos = nil
    local penCandidates = nil
    local penCandIdx = 1

    local function getModelCenter(inst, fallbackY)
        if not inst then return nil end
        if inst:IsA("Model") then
            local okB, cf, sz = pcall(function() return inst:GetBoundingBox() end)
            if okB and cf and sz then
                local y = fallbackY or (cf.Position.Y - (sz.Y * 0.5) + 3.0)
                return Vector3.new(cf.Position.X, y, cf.Position.Z), sz
            end
        end
        local p = getPos(inst)
        if p then
            return Vector3.new(p.X, fallbackY or p.Y, p.Z), Vector3.new(20, 4, 20)
        end
        return nil
    end

    local function buildPenCandidates(plot)
        if not plot then return {} end
        local list = {}
        local function addCand(label, vec)
            if not vec then return end
            for _, existing in ipairs(list) do
                if horizDist(existing.pos, vec) < 3.5 then
                    return
                end
            end
            table.insert(list, { label = label, pos = vec })
        end

        local spawnObj = plot:FindFirstChild("Spawn")
        local spPos = spawnObj and getPos(spawnObj)
        local floorY = spPos and (spPos.Y + 1.5) or nil

        -- 1. Authoritative EggGame.Zones.pen(frame) when game modules are loaded
        if zonesMod and type(zonesMod.pen) == "function" then
            local frame = getPlotFrame(plot)
            local plotId = lp and lp:GetAttribute("PlotId")
            for _, arg in ipairs({ frame, plot, plotId }) do
                if arg ~= nil then
                    local okP, r1, r2 = pcall(zonesMod.pen, arg)
                    if okP and r1 ~= nil then
                        local v1 = extractVec3(r1)
                        local v2 = extractVec3(r2)
                        local chosen = v1
                        if v1 and v2 and typeof(r1) == "Vector3" and typeof(r2) == "Vector3" then
                            local mid = (v1 + v2) * 0.5
                            if isInPenNow(plot, mid) == true and isInPenNow(plot, v1) ~= true then
                                chosen = mid
                            end
                        end
                        if chosen then
                            local y = floorY or chosen.Y
                            addCand("Zones.pen", Vector3.new(chosen.X, y, chosen.Z))
                        end
                    end
                end
            end
        end

        local base = plot:FindFirstChild("Base")
        local incs = plot:FindFirstChild("Incubators")
        local inc1 = incs and incs:FindFirstChild("Incubator1")
        local penSign = incs and incs:FindFirstChild("PenSign")
        local fence = base and base:FindFirstChild("Fence")
        local enc = base and base:FindFirstChild("Enclosure")
        local tr = base and base:FindFirstChild("Training")
        local grd = base and base:FindFirstChild("Garden")

        local inc1Pos = getPos(inc1)
        local signPos = getPos(penSign)
        local fencePos, fenceSz = getModelCenter(fence, floorY)
        local encPos, encSz = getModelCenter(enc, floorY)
        local trPos = getPos(tr)
        local grdPos = getPos(grd)

        if not penDiagLogged then
            penDiagLogged = true
            local function fp(v)
                return v and string.format("(%.1f,%.1f,%.1f)", v.X, v.Y, v.Z) or "nil"
            end
            say("Plot geometry: Spawn=" .. fp(spPos) .. " Inc1=" .. fp(inc1Pos) .. " PenSign=" .. fp(signPos))
            say("Plot geometry2: Fence=" .. fp(fencePos) .. " Enc=" .. fp(encPos) .. " Train=" .. fp(trPos) .. " Garden=" .. fp(grdPos))
        end

        -- 2. PenSign interior candidates (PenSign sits directly on the Pen border!)
        if signPos then
            local y = floorY or signPos.Y
            local ref = inc1Pos or spPos
            if ref then
                local v = Vector3.new(signPos.X - ref.X, 0, signPos.Z - ref.Z)
                if v.Magnitude > 1 then
                    local u = v.Unit
                    local perp = Vector3.new(-u.Z, 0, u.X)
                    -- Try past PenSign, and left/right of PenSign (14 studs inside)
                    addCand("PenSign+fwd16", Vector3.new(signPos.X + u.X * 16, y, signPos.Z + u.Z * 16))
                    addCand("PenSign+left14", Vector3.new(signPos.X + perp.X * 14, y, signPos.Z + perp.Z * 14))
                    addCand("PenSign+right14", Vector3.new(signPos.X - perp.X * 14, y, signPos.Z - perp.Z * 14))
                    addCand("PenSign-back14", Vector3.new(signPos.X - u.X * 14, y, signPos.Z - u.Z * 14))
                end
            end
            addCand("PenSign+Z14", Vector3.new(signPos.X, y, signPos.Z + 14))
            addCand("PenSign-Z14", Vector3.new(signPos.X, y, signPos.Z - 14))
            addCand("PenSign+X14", Vector3.new(signPos.X + 14, y, signPos.Z))
            addCand("PenSign-X14", Vector3.new(signPos.X - 14, y, signPos.Z))
        end

        -- 3. Base.Fence center & interior quadrants
        if fencePos then
            local y = floorY or fencePos.Y
            addCand("Fence.center", fencePos)
            local dx = math.min(20, math.max(10, (fenceSz and fenceSz.X or 28) * 0.28))
            local dz = math.min(20, math.max(10, (fenceSz and fenceSz.Z or 28) * 0.28))
            addCand("Fence+Z", Vector3.new(fencePos.X, y, fencePos.Z + dz))
            addCand("Fence-Z", Vector3.new(fencePos.X, y, fencePos.Z - dz))
            addCand("Fence+X", Vector3.new(fencePos.X + dx, y, fencePos.Z))
            addCand("Fence-X", Vector3.new(fencePos.X - dx, y, fencePos.Z))
        end

        -- 4. Enclosure interior quadrants (skip bare center if already tried last)
        if encPos then
            local y = floorY or encPos.Y
            local dx = math.min(20, math.max(10, (encSz and encSz.X or 28) * 0.30))
            local dz = math.min(20, math.max(10, (encSz and encSz.Z or 28) * 0.30))
            addCand("Enc+Z", Vector3.new(encPos.X, y, encPos.Z + dz))
            addCand("Enc-Z", Vector3.new(encPos.X, y, encPos.Z - dz))
            addCand("Enc+X", Vector3.new(encPos.X + dx, y, encPos.Z))
            addCand("Enc-X", Vector3.new(encPos.X - dx, y, encPos.Z))
            addCand("Enc.center", encPos)
        end

        if #list == 0 then
            local pp = getPos(plot)
            if pp then addCand("Plot.center", pp + Vector3.new(0, 3.0, 0)) end
        end
        return list
    end

    local function getCurrentPenCandidate(plot)
        if lockedPenPos then
            return lockedPenPos, "locked"
        end
        if not penCandidates or #penCandidates == 0 then
            penCandidates = buildPenCandidates(plot)
            penCandIdx = 1
        end
        if #penCandidates == 0 then
            return nil, "none"
        end
        if penCandIdx > #penCandidates then
            penCandIdx = 1
        end
        local c = penCandidates[penCandIdx]
        return c.pos, c.label
    end

    local function getPenStandPos(plot)
        local p, _ = getCurrentPenCandidate(plot)
        return p
    end

    local function getEggPrompt(plot)
        if not plot then return nil end
        local incs = plot:FindFirstChild("Incubators")
        local inc1 = incs and incs:FindFirstChild("Incubator1")
        local cp = inc1 and inc1:FindFirstChild("ControlPanel")
        local att = cp and cp:FindFirstChild("PromptAttachment")
        local pr = att and att:FindFirstChild("EggPrompt")
        if pr and pr:IsA("ProximityPrompt") then return pr end
        for _, d in ipairs(plot:GetDescendants()) do
            if d:IsA("ProximityPrompt") and d.Name == "EggPrompt" then
                return d
            end
        end
        return nil
    end

    local function getMyPenEgg(plot)
        if not plot then return nil end
        local eggsFolder = plot:FindFirstChild("Eggs")
        if not eggsFolder then return nil end
        local fallback = nil
        for _, ch in ipairs(eggsFolder:GetChildren()) do
            if ch:IsA("Model") then
                if ch:GetAttribute("OwnerUserId") == lp.UserId then
                    return ch
                end
                if not fallback then fallback = ch end
            end
        end
        return fallback
    end

    local function getTrainUpgradePrompt(plot)
        if not plot then return nil end
        local base = plot:FindFirstChild("Base")
        local tr = base and base:FindFirstChild("Training")
        local sign = tr and tr:FindFirstChild("TrainingSign")
        local board = sign and sign:FindFirstChild("Board")
        local pr = board and board:FindFirstChild("UpgradePrompt")
        if pr and pr:IsA("ProximityPrompt") then return pr end
        if tr then
            return tr:FindFirstChildWhichIsA("ProximityPrompt", true)
        end
        return nil
    end

    local function getHomeTargetPos(plot)
        if not plot then return nil end
        local eggPrompt = getEggPrompt(plot)
        local pPos = eggPrompt and getPos(eggPrompt.Parent)
        if pPos then return pPos end
        local sp = plot:FindFirstChild("Spawn")
        if sp then
            local spos = getPos(sp)
            if spos then return spos end
        end
        return getPenStandPos(plot)
    end

    -- Monitor server Notify events for diagnostics + anti-strike circuit breaker
    local notifyConn = nil
    local errorNotifies = 0
    local penRejectCount = 0
    local notifyRem = getRemote("Notify")
    if notifyRem and notifyRem:IsA("RemoteEvent") then
        notifyConn = notifyRem.OnClientEvent:Connect(function(msg, kind)
            if not alive() then return end
            local ks = tostring(kind or "")
            say("Game Notify: " .. tostring(msg) .. (#ks > 0 and (" | " .. ks) or ""))
            local ml = string.lower(tostring(msg or ""))
            if string.find(ml, "go to your pen", 1, true) then
                penRejectCount = penRejectCount + 1
            elseif string.lower(ks) == "error" and not string.find(ml, "community", 1, true) then
                errorNotifies = errorNotifies + 1
            end
        end)
    end

    local function cleanup()
        pcall(function() lp:SetAttribute("AutoSwing", false) end)
        if notifyConn then
            pcall(function() notifyConn:Disconnect() end)
            notifyConn = nil
        end
    end

    say("Walk-Only Auto-Tutorial dimulai (initial step=" .. initStep .. ", zero teleports)")
    local deadline = os.clock() + (tonumber(maxSeconds) or 150)
    local lastStep = ""
    local stepEnteredAt = os.clock()
    local homeRegressions = 0
    local lastChopAt = 0
    local promptAttempts = 0
    local hatchAttempts = 0
    local placePetAttempts = 0
    local lastLogProgressAt = 0

    local treeChopRem = getRemote("TreeChop")
    local hatchEggRem = getRemote("HatchEgg")
    local equipBestRem = getRemote("EquipBestPets")
    local trainUpgradeRem = getRemote("TrainUpgrade")
    local trainHitRem = getRemote("TrainHit")

    while alive() and os.clock() < deadline do
        local step = tostring(lp:GetAttribute("TutorialStep") or "")
        if step == "" then
            cleanup()
            say("Walk-Only Auto-Tutorial SELESAI! Trading & fitur penuh terbuka.")
            setStatus("Tutorial Complete!")
            return true, "completed"
        end

        if step ~= lastStep then
            if string.lower(lastStep) == "home" and string.lower(step) == "chop" then
                homeRegressions = homeRegressions + 1
                say("Peringatan: Tutorial mundur Home -> Chop (#" .. tostring(homeRegressions) .. "/2)")
                if homeRegressions >= 2 then
                    cleanup()
                    say("Auto-Tutorial berhenti otomatis (anti-loop safety guard).")
                    return false, "aborted_regression"
                end
            end
            say("Tutorial step: " .. step)
            setStatus("Tutorial: " .. step)
            lastStep = step
            stepEnteredAt = os.clock()
            promptAttempts = 0
            hatchAttempts = 0
            placePetAttempts = 0
            resetWalkTracker()
        end

        if errorNotifies >= 5 then
            cleanup()
            say("Auto-Tutorial berhenti otomatis karena terlalu banyak Game Notify error (" .. tostring(errorNotifies) .. ").")
            return false, "aborted_notify_errors"
        end

        local stepAge = os.clock() - stepEnteredAt
        if stepAge > 55 then
            cleanup()
            say("Auto-Tutorial timeout pada step '" .. step .. "' (>55s) — berhenti aman.")
            return false, "step_timeout:" .. step
        end

        local myPlot = findMyPlot()
        local low = string.lower(step)
        local carried = lp:GetAttribute("CarriedFruit")
        local isCarryingFruit = (type(carried) == "string" and #carried > 0) or (carried == true)

        if low == "home" or (isCarryingFruit and (low == "chop" or low == "pickup" or low == "pick" or low == "chopapple")) then
            pcall(function() lp:SetAttribute("AutoSwing", false) end)
            local homePos = getHomeTargetPos(myPlot)
            if homePos then
                local arrived, dist = walkStepToward(homePos, 7.5)
                if (os.clock() - lastLogProgressAt) >= 4.0 then
                    lastLogProgressAt = os.clock()
                    say(string.format("Jalan pulang bawa buah ke Base (jarak %.1f studs)...", dist))
                end
                if arrived then
                    local eggPrompt = getEggPrompt(myPlot)
                    if eggPrompt and eggPrompt.Enabled ~= false then
                        promptAttempts = promptAttempts + 1
                        triggerPrompt(eggPrompt, promptAttempts >= 2)
                        task.wait(0.6)
                    else
                        task.wait(0.4)
                    end
                else
                    task.wait(0.35)
                end
            else
                task.wait(0.5)
            end

        elseif low == "chop" or low == "pickup" or low == "pick" or low == "takeaxe" or low == "chopapple" then
            local fruitTool = findToolByAttr("Fruit")
            if fruitTool then
                pcall(function() lp:SetAttribute("AutoSwing", false) end)
                local eggPrompt = getEggPrompt(myPlot)
                local pPos = eggPrompt and getPos(eggPrompt.Parent)
                if pPos then
                    local arrived = walkStepToward(pPos, 6.5)
                    if arrived then
                        equipTool(fruitTool)
                        promptAttempts = promptAttempts + 1
                        triggerPrompt(eggPrompt, promptAttempts >= 2)
                        task.wait(0.65)
                    else
                        task.wait(0.35)
                    end
                else
                    task.wait(0.4)
                end
            else
                local ownFruit = findOwnTutorialFruit()
                if ownFruit then
                    pcall(function() lp:SetAttribute("AutoSwing", false) end)
                    local fPos = getPos(ownFruit)
                    if fPos then
                        local arrived = walkStepToward(fPos, 6.5)
                        if arrived then
                            local pr = ownFruit:FindFirstChildWhichIsA("ProximityPrompt", true)
                            if pr then
                                promptAttempts = promptAttempts + 1
                                triggerPrompt(pr, promptAttempts >= 2)
                            end
                            task.wait(0.65)
                        else
                            task.wait(0.35)
                        end
                    else
                        task.wait(0.4)
                    end
                else
                    local tree = findTutorialTree(myPlot)
                    if tree then
                        local tPos = getPos(tree)
                        if tPos then
                            local arrived = walkStepToward(tPos, 9.5)
                            if arrived then
                                local axe = ensureAxe()
                                if (os.clock() - lastChopAt) >= 0.45 then
                                    lastChopAt = os.clock()
                                    if treeChopRem and treeChopRem:IsA("RemoteEvent") then
                                        pcall(function() treeChopRem:FireServer(tree) end)
                                    end
                                    if axe then
                                        pcall(function() axe:Activate() end)
                                    end
                                end
                                task.wait(0.25)
                            else
                                task.wait(0.35)
                            end
                        else
                            task.wait(0.4)
                        end
                    else
                        task.wait(0.5)
                    end
                end
            end

        elseif low == "feed" then
            pcall(function() lp:SetAttribute("AutoSwing", false) end)
            local fruitTool = findToolByAttr("Fruit")
            if not fruitTool and not isCarryingFruit then
                local ownFruit = findOwnTutorialFruit()
                if ownFruit then
                    local fPos = getPos(ownFruit)
                    if fPos then
                        local arrived = walkStepToward(fPos, 6.5)
                        if arrived then
                            local pr = ownFruit:FindFirstChildWhichIsA("ProximityPrompt", true)
                            if pr then
                                promptAttempts = promptAttempts + 1
                                triggerPrompt(pr, promptAttempts >= 2)
                            end
                            task.wait(0.6)
                        else
                            task.wait(0.35)
                        end
                    else
                        task.wait(0.4)
                    end
                else
                    local eggPrompt = getEggPrompt(myPlot)
                    local pPos = eggPrompt and getPos(eggPrompt.Parent)
                    if pPos then
                        local arrived = walkStepToward(pPos, 6.5)
                        if arrived then
                            promptAttempts = promptAttempts + 1
                            triggerPrompt(eggPrompt, promptAttempts >= 2)
                            task.wait(0.65)
                        else
                            task.wait(0.35)
                        end
                    else
                        task.wait(0.5)
                    end
                end
            else
                local eggPrompt = getEggPrompt(myPlot)
                local pPos = eggPrompt and getPos(eggPrompt.Parent)
                if pPos then
                    local arrived = walkStepToward(pPos, 6.5)
                    if arrived then
                        if fruitTool then equipTool(fruitTool) end
                        promptAttempts = promptAttempts + 1
                        triggerPrompt(eggPrompt, promptAttempts >= 2)
                        task.wait(0.65)
                    else
                        task.wait(0.35)
                    end
                else
                    task.wait(0.45)
                end
            end

        elseif low == "take" or low == "takeegg" then
            pcall(function() lp:SetAttribute("AutoSwing", false) end)
            local char = lp.Character
            local hum = char and char:FindFirstChildOfClass("Humanoid")
            if hum then pcall(function() hum:UnequipTools() end) end
            local eggPrompt = getEggPrompt(myPlot)
            local pPos = eggPrompt and getPos(eggPrompt.Parent)
            if pPos then
                local arrived = walkStepToward(pPos, 6.5)
                if arrived then
                    promptAttempts = promptAttempts + 1
                    triggerPrompt(eggPrompt, promptAttempts >= 2)
                    task.wait(0.75)
                else
                    task.wait(0.35)
                end
            else
                task.wait(0.45)
            end

        elseif low == "placeegg" or low == "dropegg" then
            pcall(function() lp:SetAttribute("AutoSwing", false) end)
            local eggTool = findToolByAttr("EggId")
            if eggTool then
                local penPos, penLbl = getCurrentPenCandidate(myPlot)
                local char = lp.Character
                local hrp = char and char:FindFirstChild("HumanoidRootPart")
                local inPen = hrp and isInPenNow(myPlot, hrp.Position)
                local arrived = (inPen == true) or (penPos == nil) or walkStepToward(penPos, 3.0)
                if arrived and inPen == false and penPos then
                    walkStepToward(penPos, 1.0)
                    task.wait(0.35)
                elseif arrived then
                    local beforeRej = penRejectCount
                    equipTool(eggTool)
                    pcall(function() eggTool:Activate() end)
                    task.wait(0.75)
                    local stepAfter = tostring(lp:GetAttribute("TutorialStep") or "")
                    if string.lower(stepAfter) ~= low then
                        if hrp then
                            lockedPenPos = hrp.Position
                            say(string.format("Pen spot TERKUNCI (%s @ %.1f,%.1f,%.1f)!", tostring(penLbl), hrp.Position.X, hrp.Position.Y, hrp.Position.Z))
                        end
                    elseif penRejectCount > beforeRej then
                        -- Server confirmed this spot is outside Pen -> advance cleanly to next candidate!
                        if penCandidates and penCandIdx < #penCandidates then
                            penCandIdx = penCandIdx + 1
                            local nextP, nextLbl = getCurrentPenCandidate(myPlot)
                            resetWalkTracker()
                            say(string.format("Spot '%s' di luar Pen -> pindah ke kandidat #%d '%s' (%.1f,%.1f)", tostring(penLbl), penCandIdx, tostring(nextLbl), nextP and nextP.X or 0, nextP and nextP.Z or 0))
                        else
                            errorNotifies = errorNotifies + 1
                        end
                    elseif eggTool.Parent == lp.Character and type(firesignal) == "function" then
                        pcall(firesignal, eggTool.Activated)
                        task.wait(0.55)
                    end
                else
                    task.wait(0.35)
                end
            else
                local eggPrompt = getEggPrompt(myPlot)
                local pPos = eggPrompt and getPos(eggPrompt.Parent)
                if pPos then
                    local arrived = walkStepToward(pPos, 6.5)
                    if arrived then
                        promptAttempts = promptAttempts + 1
                        triggerPrompt(eggPrompt, promptAttempts >= 2)
                        task.wait(0.7)
                    else
                        task.wait(0.35)
                    end
                else
                    task.wait(0.45)
                end
            end

        elseif low == "hatch" or low == "hatchwait" then
            pcall(function() lp:SetAttribute("AutoSwing", false) end)
            local char = lp.Character
            local hum = char and char:FindFirstChildOfClass("Humanoid")
            if hum and findToolByAttr("EggId") then
                pcall(function() hum:UnequipTools() end)
            end
            local eggModel = getMyPenEgg(myPlot)
            if eggModel then
                local ePos = getPos(eggModel)
                local arrived = (ePos == nil) or walkStepToward(ePos, 6.5)
                if arrived then
                    local isReady = (eggModel:GetAttribute("Ready") == true) or (stepAge >= 2.2)
                    if isReady then
                        hatchAttempts = hatchAttempts + 1
                        local pr = eggModel:FindFirstChildWhichIsA("ProximityPrompt", true)
                        if pr then triggerPrompt(pr, hatchAttempts >= 2) end
                        if hatchEggRem and hatchEggRem:IsA("RemoteEvent") then
                            pcall(function() hatchEggRem:FireServer(eggModel) end)
                            if hatchAttempts >= 3 then
                                local altId = eggModel:GetAttribute("EggId") or eggModel:GetAttribute("Id") or eggModel.Name
                                pcall(function() hatchEggRem:FireServer(altId) end)
                            end
                        end
                    end
                    task.wait(0.55)
                else
                    task.wait(0.35)
                end
            else
                task.wait(0.45)
            end

        elseif low == "placepet" or low == "droppet" then
            pcall(function() lp:SetAttribute("AutoSwing", false) end)
            local penPos, penLbl = getCurrentPenCandidate(myPlot)
            local char = lp.Character
            local hrp = char and char:FindFirstChild("HumanoidRootPart")
            local inPen = hrp and isInPenNow(myPlot, hrp.Position)
            local arrived = (inPen == true) or (penPos == nil) or walkStepToward(penPos, 3.0)
            if arrived and inPen == false and penPos then
                walkStepToward(penPos, 1.0)
                task.wait(0.35)
            elseif arrived then
                local beforeRej = penRejectCount
                placePetAttempts = placePetAttempts + 1
                local petTool = findToolByAttr("PetId")
                if petTool then
                    equipTool(petTool)
                    pcall(function() petTool:Activate() end)
                    task.wait(0.65)
                    local stepAfter = tostring(lp:GetAttribute("TutorialStep") or "")
                    if string.lower(stepAfter) == low and penRejectCount > beforeRej then
                        if penCandidates and penCandIdx < #penCandidates then
                            penCandIdx = penCandIdx + 1
                            resetWalkTracker()
                            say("Spot Pet '" .. tostring(penLbl) .. "' di luar Pen -> coba kandidat #" .. tostring(penCandIdx))
                        end
                    elseif string.lower(stepAfter) == low and petTool.Parent == lp.Character and type(firesignal) == "function" then
                        pcall(firesignal, petTool.Activated)
                        task.wait(0.45)
                    end
                end
                if placePetAttempts >= 2 and equipBestRem and equipBestRem:IsA("RemoteEvent") then
                    pcall(function() equipBestRem:FireServer() end)
                end
                task.wait(0.55)
            else
                task.wait(0.35)
            end

        elseif low == "upgrade" or low == "upgradelog" then
            pcall(function() lp:SetAttribute("AutoSwing", false) end)
            local pr = getTrainUpgradePrompt(myPlot)
            local pPos = pr and getPos(pr.Parent)
            if pPos then
                local arrived = walkStepToward(pPos, 6.5)
                if arrived then
                    promptAttempts = promptAttempts + 1
                    triggerPrompt(pr, promptAttempts >= 2)
                    if trainUpgradeRem and trainUpgradeRem:IsA("RemoteEvent") then
                        pcall(function() trainUpgradeRem:FireServer() end)
                    end
                    task.wait(0.6)
                else
                    task.wait(0.35)
                end
            else
                if trainUpgradeRem and trainUpgradeRem:IsA("RemoteEvent") then
                    pcall(function() trainUpgradeRem:FireServer() end)
                end
                task.wait(0.55)
            end

        elseif low == "train" then
            local base = myPlot and myPlot:FindFirstChild("Base")
            local tr = base and base:FindFirstChild("Training")
            local spot = tr and (tr:FindFirstChild("TrainingSpot") or tr:FindFirstChild("TrainingPad"))
            local spotPos = getPos(spot) or getPos(tr)
            local arrived = (spotPos == nil) or walkStepToward(spotPos, 5.5)
            if arrived then
                local axe = ensureAxe()
                pcall(function() lp:SetAttribute("AutoSwing", true) end)
                if (os.clock() - lastChopAt) >= 0.45 then
                    lastChopAt = os.clock()
                    if axe then pcall(function() axe:Activate() end) end
                    if tr and treeChopRem and treeChopRem:IsA("RemoteEvent") then
                        pcall(function() treeChopRem:FireServer(tr) end)
                    end
                    if trainHitRem and trainHitRem:IsA("RemoteEvent") then
                        pcall(function() trainHitRem:FireServer() end)
                    end
                end
                task.wait(0.25)
            else
                task.wait(0.35)
            end

        else
            pcall(function() lp:SetAttribute("AutoSwing", false) end)
            task.wait(0.5)
        end
    end

    cleanup()
    local finalStep = tostring(lp:GetAttribute("TutorialStep") or "")
    if finalStep == "" then
        say("Walk-Only Auto-Tutorial SELESAI! Trading & fitur penuh terbuka.")
        return true, "completed"
    end
    say("Walk-Only Auto-Tutorial timed out at step=" .. finalStep)
    return false, "timeout:" .. finalStep
end
