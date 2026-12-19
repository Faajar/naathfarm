-- ============================================================================
-- NaathFarm — Chop a Tree and Grow an Egg Trade Sender (Farmer -> Banker) v1.0
-- Joins Banker's JobId / Private Server, collects eligible TimePoints (P),
-- Chocolate, Eggs, Pets, and Fruits (respecting Secured / Protect guard),
-- transfers in batches of MaxItems (8) via EggGame.Remotes.Trade, and emits
-- [TRADE_DONE] so Master resumes farming automatically.
-- ============================================================================

if type(_G.__NAATH_TEARDOWN) == "function" then
    pcall(_G.__NAATH_TEARDOWN)
end

local running = true
_G.__NAATH_TEARDOWN = function()
    running = false
end

local Players = game:GetService("Players")
local RS = game:GetService("ReplicatedStorage")
local lp = Players.LocalPlayer

local CFG = NAATH_TRADE_CONFIG or {}
local RECEIVER_UID = tonumber(CFG.receiver_user_id) or 0
local RECEIVER_NAME = tostring(CFG.receiver_username or "")
local RECEIVER_POS = nil
if type(CFG.receiver_pos) == "table" and tonumber(CFG.receiver_pos[1]) and tonumber(CFG.receiver_pos[2]) and tonumber(CFG.receiver_pos[3]) then
    RECEIVER_POS = Vector3.new(tonumber(CFG.receiver_pos[1]), tonumber(CFG.receiver_pos[2]), tonumber(CFG.receiver_pos[3]))
end
local FILTERS = type(CFG.filters) == "table" and CFG.filters or {}
local PROTECT_TEAM = (FILTERS.protect_team ~= false)

local WANT_TIMEPOINTS = (FILTERS.timepoints ~= false)
local WANT_CHOCOLATE = (FILTERS.chocolate ~= false)
local WANT_EGGS = (FILTERS.eggs ~= false)
local WANT_PETS = (FILTERS.pets ~= false)
local WANT_MUTATED_FRUITS = (FILTERS.mutated_fruits ~= false)
local WANT_ALL_FRUITS = (FILTERS.all_fruits == true)

local function esc(s)
    return tostring(s or ""):gsub("\\", "\\\\"):gsub('"', '\\"'):gsub("\n", " "):gsub("\r", "")
end

local function logEv(msg)
    print("[TRADE_EVENT] " .. tostring(msg))
end

local finishedEmitted = false
local function finishTrade(ok, sentCount, summary)
    if finishedEmitted then return end
    finishedEmitted = true
    local n = math.floor(tonumber(sentCount) or 0)
    print(string.format(
        '[TRADE_DONE] {"ok":%s,"sent":%d,"summary":"%s"}',
        ok and "true" or "false",
        n,
        esc(summary)
    ))
    print(string.format(
        '[TRACKSTATS] {"primary":"Trade %s","secondary":"%d sent","activity":"%s"}',
        ok and "Done" or "Failed",
        n,
        esc(summary)
    ))
end

local function waitForTradeRemote(timeoutSec)
    local deadline = os.clock() + (timeoutSec or 18)
    while running and os.clock() < deadline do
        local eg = RS:FindFirstChild("EggGame")
        local rems = eg and eg:FindFirstChild("Remotes")
        local tr = rems and rems:FindFirstChild("Trade")
        if tr and tr:IsA("RemoteEvent") then
            return tr
        end
        task.wait(0.3)
    end
    return nil
end

local function getTradeConfig()
    local maxItems = 8
    local saveDelay = 1.6
    local reqCooldown = 3.2
    for _, folderName in ipairs({ "Shared", "EggGame" }) do
        local parentFolder = RS:FindFirstChild(folderName)
        local cm = parentFolder and parentFolder:FindFirstChild("Config")
        if cm and cm:IsA("ModuleScript") then
            local ok, C = pcall(require, cm)
            if ok and type(C) == "table" and type(C.Trade) == "table" then
                maxItems = math.max(1, math.floor(tonumber(C.Trade.MaxItems) or 8))
                saveDelay = math.max(1.2, tonumber(C.Trade.SaveDelay) or 1.6)
                reqCooldown = math.max(2.5, tonumber(C.Trade.RequestCooldown) or 3.2)
                break
            end
        end
    end
    return maxItems, saveDelay, reqCooldown
end

local function findReceiverPlayer()
    for _, p in ipairs(Players:GetPlayers()) do
        if p ~= lp then
            if RECEIVER_UID > 0 and p.UserId == RECEIVER_UID then
                return p
            end
            if #RECEIVER_NAME > 0 and string.lower(p.Name) == string.lower(RECEIVER_NAME) then
                return p
            end
        end
    end
    return nil
end

local function resolveReceiverGoal(targetPlayer)
    local recChar = targetPlayer and targetPlayer.Character
    local recHrp = recChar and recChar:FindFirstChild("HumanoidRootPart")
    if recHrp then
        return recHrp.Position, true
    end
    if RECEIVER_POS then
        return RECEIVER_POS, false
    end
    local plots = workspace:FindFirstChild("Plots")
    if plots and targetPlayer then
        local tUid = targetPlayer.UserId
        local tPid = targetPlayer:GetAttribute("PlotId")
        for _, pl in ipairs(plots:GetChildren()) do
            if pl:GetAttribute("OwnerUserId") == tUid or (tPid ~= nil and (pl.Name == ("Plot" .. tostring(tPid)) or tostring(pl:GetAttribute("PlotId") or "") == tostring(tPid))) then
                local sp = pl:FindFirstChild("Spawn")
                if sp and sp:IsA("BasePart") then
                    return sp.Position, false
                end
                local okP, piv = pcall(function() return pl:GetPivot() end)
                if okP and piv then
                    return piv.Position, false
                end
            end
        end
    end
    local lobby = workspace:FindFirstChild("Lobby")
    if lobby then
        local okL, piv = pcall(function() return lobby:GetPivot() end)
        if okL and piv then
            return piv.Position, false
        end
    end
    return Vector3.new(0, 3, 0), false
end

-- 100% legit walking ONLY (NEVER PivotTo / CFrame teleport — Chop a Tree server anti-cheat bans teleports!)
-- Uses fence-free center corridor routing (Plot -> |Z|=92 road -> Banker X -> Banker Plot) + streaming handoff.
local function walkNearReceiver(targetPlayer, maxWaitSec)
    if not lp or not targetPlayer then return -1 end
    local deadline = os.clock() + (tonumber(maxWaitSec) or 40)
    local lastCheckAt = os.clock()
    local lastCheckPos = nil
    local sideSign = 1
    local detourUntil = 0
    local detourGoal = nil
    local lastLogAt = 0
    local exitedOwnPlot = false
    local alignedCorridorX = false

    while running and os.clock() < deadline do
        local myChar = lp.Character
        local myHrp = myChar and myChar:FindFirstChild("HumanoidRootPart")
        local hum = myChar and myChar:FindFirstChildOfClass("Humanoid")
        if not myHrp or not hum then
            task.wait(0.35)
        else
            local targetPos, streamed = resolveReceiverGoal(targetPlayer)
            local myPos = myHrp.Position
            local dx = targetPos.X - myPos.X
            local dz = targetPos.Z - myPos.Z
            local dist = math.sqrt(dx * dx + dz * dz)
            if streamed and dist <= 8.5 then
                return math.floor(dist * 10 + 0.5) / 10
            end
            if not streamed and dist <= 6.0 then
                task.wait(0.4)
            else
                -- Fence-free 3-phase road routing when crossing between plots (avoids plot side fences!)
                local navTarget = targetPos
                if dist <= 45 then
                    exitedOwnPlot = true
                    alignedCorridorX = true
                else
                    local mySignZ = myPos.Z >= 0 and 1 or -1
                    local tgtSignZ = targetPos.Z >= 0 and 1 or -1
                    local needCorridor = (math.abs(dx) > 22) and (math.abs(myPos.Z) > 106 or math.abs(targetPos.Z) > 106)
                    if needCorridor then
                        if not exitedOwnPlot and math.abs(myPos.Z) > 102 then
                            navTarget = Vector3.new(myPos.X, myPos.Y, mySignZ * 92)
                        else
                            exitedOwnPlot = true
                            if not alignedCorridorX and math.abs(targetPos.X - myPos.X) > 16 then
                                navTarget = Vector3.new(targetPos.X, targetPos.Y, tgtSignZ * 92)
                            else
                                alignedCorridorX = true
                            end
                        end
                    end
                end

                local ndx = navTarget.X - myPos.X
                local ndz = navTarget.Z - myPos.Z
                local ndist = math.sqrt(ndx * ndx + ndz * ndz)
                local now = os.clock()
                local flat = Vector3.new(ndx, 0, ndz)
                local unit = flat.Magnitude > 0.05 and flat.Unit or Vector3.new(1, 0, 0)

                if lastCheckPos == nil then
                    lastCheckPos = myPos
                    lastCheckAt = now
                elseif (now - lastCheckAt) >= 1.8 then
                    local mdx = myPos.X - lastCheckPos.X
                    local mdz = myPos.Z - lastCheckPos.Z
                    local moved = math.sqrt(mdx * mdx + mdz * mdz)
                    lastCheckPos = myPos
                    lastCheckAt = now
                    if moved < 1.3 then
                        pcall(function() hum.Jump = true end)
                        local perp = Vector3.new(-unit.Z, 0, unit.X) * sideSign
                        sideSign = -sideSign
                        detourGoal = Vector3.new(myPos.X + perp.X * 10 + unit.X * 5, myPos.Y, myPos.Z + perp.Z * 10 + unit.Z * 5)
                        detourUntil = now + 1.0
                    end
                end

                local goal
                if now < detourUntil and detourGoal then
                    goal = detourGoal
                elseif ndist > 26 then
                    goal = Vector3.new(myPos.X + unit.X * 24, navTarget.Y, myPos.Z + unit.Z * 24)
                elseif streamed and navTarget == targetPos and ndist > 4.5 then
                    goal = Vector3.new(targetPos.X - unit.X * 4, targetPos.Y, targetPos.Z - unit.Z * 4)
                else
                    goal = navTarget
                end

                pcall(function() hum:MoveTo(goal) end)
                if (now - lastLogAt) >= 5.0 and dist > 12 then
                    lastLogAt = now
                    logEv(string.format("Walking to Banker @%s (dist=%.1f studs, streamed=%s)...", targetPlayer.Name, dist, tostring(streamed)))
                end
                task.wait(0.35)
            end
        end
    end
    local myChar = lp.Character
    local recChar = targetPlayer.Character
    local myHrp = myChar and myChar:FindFirstChild("HumanoidRootPart")
    local recHrp = recChar and recChar:FindFirstChild("HumanoidRootPart")
    if myHrp and recHrp then
        return math.floor(((myHrp.Position - recHrp.Position).Magnitude) * 10 + 0.5) / 10
    end
    return -1
end

local function collectEligibleAssets()
    local pts = WANT_TIMEPOINTS and math.max(0, math.floor(tonumber(lp and lp:GetAttribute("TimePoints")) or 0)) or 0
    local choco = WANT_CHOCOLATE and math.max(0, math.floor(tonumber(lp and lp:GetAttribute("Chocolate")) or 0)) or 0
    local items = {}

    local function scanContainer(container, isEquippedChar)
        if not container then return end
        for _, tool in ipairs(container:GetChildren()) do
            if tool:IsA("Tool") then
                local secured = (tool:GetAttribute("Secured") == true) or (tool:GetAttribute("locked") == true)
                if not (PROTECT_TEAM and (secured or isEquippedChar)) then
                    local petId = tool:GetAttribute("PetId")
                    local eggId = tool:GetAttribute("EggId")
                    local fruitAttr = tool:GetAttribute("Fruit")

                    if type(petId) == "string" and #petId > 0 then
                        if WANT_PETS then
                            table.insert(items, { kind = "pet", id = petId, tool = tool })
                        end
                    elseif type(eggId) == "string" and #eggId > 0 then
                        if WANT_EGGS then
                            table.insert(items, { kind = "egg", id = eggId, tool = tool })
                        end
                    elseif fruitAttr ~= nil then
                        local mut = tostring(tool:GetAttribute("Mutation") or "")
                        local giant = tonumber(tool:GetAttribute("Giant")) or 0
                        local isSpecial = (#mut > 0 and string.lower(mut) ~= "normal") or (giant > 0)
                        if (WANT_MUTATED_FRUITS and isSpecial) or WANT_ALL_FRUITS then
                            table.insert(items, { kind = "fruit", tool = tool })
                        end
                    end
                end
            end
        end
    end

    scanContainer(lp and lp:FindFirstChild("Backpack"), false)
    if not PROTECT_TEAM then
        scanContainer(lp and lp.Character, true)
    end
    return pts, choco, items
end

-- Trade state listener
local tradeOpen = false
local tradeClosed = false
local closeReason = ""
local lastState = nil
local tradeRem = waitForTradeRemote(20)

if not tradeRem then
    finishTrade(false, 0, "EggGame.Remotes.Trade not found")
    return
end

tradeRem.OnClientEvent:Connect(function(kind, a, _b)
    if not running then return end
    local op = tostring(kind or "")
    local data = type(a) == "table" and a or nil
    if type(kind) == "table" then
        op = tostring(kind.kind or kind.op or kind.event or kind.type or "")
        data = kind
    end

    if op == "state" or op == "open" or op == "update" then
        tradeOpen = true
        tradeClosed = false
        lastState = data or {}
    elseif op == "closed" or op == "done" or op == "declined" or op == "failed" then
        tradeOpen = false
        tradeClosed = true
        closeReason = type(a) == "string" and a or (data and tostring(data.reason or data.status or op) or op)
    else
        logEv("Trade server msg [" .. op .. "]: " .. tostring(a))
    end
end)

local lastNotifyErr = ""
local egNotify = RS:FindFirstChild("EggGame") and RS.EggGame:FindFirstChild("Remotes") and RS.EggGame.Remotes:FindFirstChild("Notify")
if egNotify and egNotify:IsA("RemoteEvent") then
    egNotify.OnClientEvent:Connect(function(a1, a2)
        if running then
            local msg = tostring(a1 or "")
            local kind = tostring(a2 or "")
            logEv("Game Notify: " .. msg .. (kind ~= "" and (" | " .. kind) or ""))
            if string.lower(kind) == "error" or string.find(string.lower(msg), "tutorial", 1, true)
                or string.find(string.lower(msg), "trade", 1, true) then
                lastNotifyErr = msg
            end
        end
    end)
end

-- 1) Wait for LocalPlayer + DataStore attributes (TimePoints loads together with TutorialStep) + Backpack
local bootWait = os.clock()
while running and os.clock() - bootWait < 18 do
    if not lp then lp = Players.LocalPlayer end
    if lp and lp:FindFirstChild("Backpack") and lp:GetAttribute("TimePoints") ~= nil then
        break
    end
    task.wait(0.4)
end
task.wait(1.0)

-- 1b) Walk-Only Auto-Tutorial (ZERO teleports — anti-ban safe) if Sender has not finished tutorial yet
local myTutNow = tostring(lp and lp:GetAttribute("TutorialStep") or "")
if myTutNow ~= "" then
    if type(NAATH_CHOPTREE_AUTO_TUTORIAL) == "function" then
        logEv("Sender tutorial belum selesai (step=" .. myTutNow .. ") — menjalankan Walk-Only Auto-Tutorial (zero teleport)...")
        print(string.format('[TRACKSTATS] {"primary":"Walk Auto-Tutorial","secondary":"Step: %s","activity":"Finishing Tutorial..."}', esc(myTutNow)))
        local okTut, tutDone, tutReason = pcall(
            NAATH_CHOPTREE_AUTO_TUTORIAL,
            logEv,
            135,
            function() return running end
        )
        myTutNow = tostring(lp and lp:GetAttribute("TutorialStep") or "")
        if not okTut or not tutDone or myTutNow ~= "" then
            finishTrade(false, 0, "Auto-Tutorial belum tuntas (" .. tostring(okTut and tutReason or tutDone) .. ", step=" .. myTutNow .. ")")
            return
        end
    else
        finishTrade(false, 0, "Tutorial belum selesai (step=" .. myTutNow .. ") dan helper walk-only tidak tersedia")
        return
    end
end

-- 2) Wait for target Banker in server (up to 24s)
local targetPlayer = nil
local findStart = os.clock()
while running and os.clock() - findStart < 24 do
    targetPlayer = findReceiverPlayer()
    if targetPlayer then break end
    task.wait(0.8)
end

if not targetPlayer then
    finishTrade(false, 0, "Banker not in server (UID " .. tostring(RECEIVER_UID) .. ")")
    return
end

-- Check if Banker still has an unfinished tutorial (give 10s grace in case Banker is finishing last step)
local recTutWait = os.clock()
while running and os.clock() - recTutWait < 10 do
    local rt = tostring(targetPlayer and targetPlayer:GetAttribute("TutorialStep") or "")
    if rt == "" then break end
    task.wait(0.6)
end
local finalRecTut = tostring(targetPlayer and targetPlayer:GetAttribute("TutorialStep") or "")
if finalRecTut ~= "" then
    finishTrade(false, 0, "Banker @" .. targetPlayer.Name .. " must finish tutorial first (" .. finalRecTut .. ")")
    return
end

local MAX_ITEMS, SAVE_DELAY, REQ_COOLDOWN = getTradeConfig()
local scriptStart = os.clock()

local initPts, initChoco, initItems = collectEligibleAssets()
if initPts <= 0 and initChoco <= 0 and #initItems == 0 then
    logEv("No eligible TimePoints, Chocolate, Eggs, Pets, or Fruits to trade.")
    finishTrade(true, 0, "Nothing eligible to trade")
    return
end

logEv(string.format(
    "Found @%s — eligible: %d P, %d Choco, %d items (MaxItems=%d)",
    targetPlayer.Name, initPts, initChoco, #initItems, MAX_ITEMS
))

local totalPtsSent = 0
local totalChocoSent = 0
local totalPetsSent = 0
local totalEggsSent = 0
local totalFruitsSent = 0
local tradesCompleted = 0
local lastErr = ""

local batchNum = 0
while running and batchNum < 6 and (os.clock() - scriptStart) < 95 do
    local curPts, curChoco, curItems = collectEligibleAssets()
    if curPts <= 0 and curChoco <= 0 and #curItems == 0 then
        break
    end
    batchNum = batchNum + 1

    local batchPets, batchEggs, batchFruits = {}, {}, {}
    local batchFruitRefs = {}
    local takeN = math.min(#curItems, MAX_ITEMS)
    for i = 1, takeN do
        local it = curItems[i]
        if it.kind == "pet" then
            table.insert(batchPets, it.id)
        elseif it.kind == "egg" then
            table.insert(batchEggs, it.id)
        elseif it.kind == "fruit" then
            table.insert(batchFruits, it.tool)
            table.insert(batchFruitRefs, it.tool)
        end
    end

    -- Refresh target presence & walk legitimately within PromptDistance (<= 12 studs) — ZERO teleports
    targetPlayer = findReceiverPlayer()
    if not targetPlayer then
        lastErr = "Banker left server mid-sweep"
        break
    end
    walkNearReceiver(targetPlayer, 40)

    -- Open trade session (retry request every REQ_COOLDOWN up to 28s)
    tradeOpen = false
    tradeClosed = false
    closeReason = ""
    lastState = nil

    local reqStart = os.clock()
    local nextReqAt = 0
    lastNotifyErr = ""
    local myTut = tostring(lp and lp:GetAttribute("TutorialStep") or "")
    local recTut = tostring(targetPlayer and targetPlayer:GetAttribute("TutorialStep") or "")
    while running and not tradeOpen and (os.clock() - reqStart) < 28 do
        if os.clock() >= nextReqAt then
            nextReqAt = os.clock() + REQ_COOLDOWN
            local distNow = walkNearReceiver(targetPlayer, 8)
            if distNow >= 0 and distNow <= 12.5 then
                pcall(function() tradeRem:FireServer("request", targetPlayer.UserId) end)
                logEv(string.format(
                    "Requested trade with @%s (batch #%d | dist=%s | tut=%s/%s)",
                    targetPlayer.Name,
                    batchNum,
                    tostring(distNow),
                    myTut ~= "" and myTut or "done",
                    recTut ~= "" and recTut or "done"
                ))
            else
                logEv(string.format("Still approaching @%s (dist=%s studs)...", targetPlayer.Name, tostring(distNow)))
            end
        end
        if lastNotifyErr ~= "" and string.find(string.lower(lastNotifyErr), "tutorial", 1, true) then
            break
        end
        task.wait(0.35)
    end

    if not tradeOpen then
        lastErr = lastNotifyErr ~= "" and ("Server: " .. lastNotifyErr) or "Banker did not accept trade request (24s)"
        break
    end

    local beforePts = math.floor(tonumber(lp:GetAttribute("TimePoints")) or 0)
    local beforeChoco = math.floor(tonumber(lp:GetAttribute("Chocolate")) or 0)

    -- Submit complete offer table (exact TradeMenu format)
    local offerPayload = {
        pets = batchPets,
        eggs = batchEggs,
        fruits = batchFruits,
        points = curPts,
        chocolate = curChoco,
    }
    pcall(function() tradeRem:FireServer("offer", offerPayload) end)
    logEv(string.format(
        "Offered batch #%d: %d P, %d Choco, %d Pets, %d Eggs, %d Fruits",
        batchNum, curPts, curChoco, #batchPets, #batchEggs, #batchFruits
    ))
    task.wait(0.7)

    -- Press Ready and wait for countdown (5s) + server close
    local readyPressedAt = 0
    local waitCloseStart = os.clock()
    while running and not tradeClosed and (os.clock() - waitCloseStart) < 30 do
        local meReady = lastState and (lastState.readyMine == true)
        if not meReady and (os.clock() - readyPressedAt) >= 1.5 then
            readyPressedAt = os.clock()
            pcall(function() tradeRem:FireServer("ready", true) end)
        end
        task.wait(0.35)
    end

    if not tradeClosed then
        pcall(function() tradeRem:FireServer("cancel") end)
        lastErr = "Trade countdown timed out (30s)"
        break
    end

    -- Verify actual transfer post-close (wait briefly for attribute/tool replication)
    task.wait(SAVE_DELAY)
    local afterPts = math.floor(tonumber(lp:GetAttribute("TimePoints")) or 0)
    local afterChoco = math.floor(tonumber(lp:GetAttribute("Chocolate")) or 0)
    local deltaPts = math.max(0, beforePts - afterPts)
    local deltaChoco = math.max(0, beforeChoco - afterChoco)

    local transferredItems = 0
    for _, tool in ipairs(batchFruitRefs) do
        if not tool or tool.Parent == nil or (tool.Parent ~= lp:FindFirstChild("Backpack") and tool.Parent ~= lp.Character) then
            transferredItems = transferredItems + 1
        end
    end
    local remIds = {}
    local bp = lp:FindFirstChild("Backpack")
    if bp then
        for _, ch in ipairs(bp:GetChildren()) do
            if ch:IsA("Tool") then
                local pid = ch:GetAttribute("PetId")
                local eid = ch:GetAttribute("EggId")
                if type(pid) == "string" then remIds[pid] = true end
                if type(eid) == "string" then remIds[eid] = true end
            end
        end
    end
    local movedPets, movedEggs = 0, 0
    for _, pid in ipairs(batchPets) do
        if not remIds[pid] then movedPets = movedPets + 1 end
    end
    for _, eid in ipairs(batchEggs) do
        if not remIds[eid] then movedEggs = movedEggs + 1 end
    end

    local lowReason = string.lower(tostring(closeReason or ""))
    local batchMovedAnything = (deltaPts > 0) or (deltaChoco > 0) or (movedPets > 0) or (movedEggs > 0) or (transferredItems > 0)
    if batchMovedAnything then
        tradesCompleted = tradesCompleted + 1
        totalPtsSent = totalPtsSent + deltaPts
        totalChocoSent = totalChocoSent + deltaChoco
        totalPetsSent = totalPetsSent + movedPets
        totalEggsSent = totalEggsSent + movedEggs
        totalFruitsSent = totalFruitsSent + transferredItems
        logEv(string.format(
            "Batch #%d transferred: %d P, %d Choco, %d Pets, %d Eggs, %d Fruits",
            batchNum, deltaPts, deltaChoco, movedPets, movedEggs, transferredItems
        ))
    else
        lastErr = "Trade closed without transfer (" .. (lowReason ~= "" and lowReason or "cancelled") .. ")"
        logEv(lastErr)
        break
    end
end

local totalUnits = totalPetsSent + totalEggsSent + totalFruitsSent
    + (totalPtsSent > 0 and 1 or 0)
    + (totalChocoSent > 0 and 1 or 0)

local sumParts = {}
if totalPtsSent > 0 then table.insert(sumParts, tostring(totalPtsSent) .. " P") end
if totalChocoSent > 0 then table.insert(sumParts, tostring(totalChocoSent) .. " Choco") end
if totalEggsSent > 0 then table.insert(sumParts, tostring(totalEggsSent) .. " Eggs") end
if totalPetsSent > 0 then table.insert(sumParts, tostring(totalPetsSent) .. " Pets") end
if totalFruitsSent > 0 then table.insert(sumParts, tostring(totalFruitsSent) .. " Fruits") end

if tradesCompleted > 0 then
    local summary = table.concat(sumParts, " · ") .. " (" .. tostring(tradesCompleted) .. " trade" .. (tradesCompleted > 1 and "s" or "") .. ")"
    finishTrade(true, totalUnits, summary)
else
    finishTrade(false, 0, lastErr ~= "" and lastErr or "No items transferred")
end
