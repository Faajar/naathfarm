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
local FILTERS = type(CFG.filters) == "table" and CFG.filters or {}
local PROTECT_TEAM = (FILTERS.protect_team ~= false)

local WANT_TIMEPOINTS = (FILTERS.timepoints ~= false)
local WANT_CHOCOLATE = (FILTERS.chocolate ~= false)
local WANT_EGGS = (FILTERS.eggs ~= false)
local WANT_PETS = (FILTERS.pets ~= false) and (FILTERS.pets_mounts ~= false)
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
    local sh = RS:FindFirstChild("Shared")
    local cm = sh and sh:FindFirstChild("Config")
    if cm and cm:IsA("ModuleScript") then
        local ok, C = pcall(require, cm)
        if ok and type(C) == "table" and type(C.Trade) == "table" then
            maxItems = math.max(1, math.floor(tonumber(C.Trade.MaxItems) or 8))
            saveDelay = math.max(1.2, tonumber(C.Trade.SaveDelay) or 1.6)
            reqCooldown = math.max(2.5, tonumber(C.Trade.RequestCooldown) or 3.2)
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

-- 100% legit walking ONLY (NEVER PivotTo / CFrame teleport — Chop a Tree server anti-cheat bans teleports!)
local function walkNearReceiver(targetPlayer, maxWaitSec)
    if not lp or not targetPlayer then return -1 end
    local deadline = os.clock() + (tonumber(maxWaitSec) or 14)
    while running and os.clock() < deadline do
        local myChar = lp.Character
        local recChar = targetPlayer.Character
        local myHrp = myChar and myChar:FindFirstChild("HumanoidRootPart")
        local recHrp = recChar and recChar:FindFirstChild("HumanoidRootPart")
        local hum = myChar and myChar:FindFirstChildOfClass("Humanoid")
        if not myHrp or not recHrp then
            return -1
        end
        local dist = (myHrp.Position - recHrp.Position).Magnitude
        if dist <= 9.5 then
            return math.floor(dist * 10 + 0.5) / 10
        end
        if hum then
            local dir = recHrp.Position - myHrp.Position
            local goal = dir.Magnitude > 4 and (recHrp.Position - dir.Unit * 4) or recHrp.Position
            pcall(function() hum:MoveTo(goal) end)
        end
        task.wait(0.4)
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

-- 1b) Safety check: NEVER teleport-complete tutorial (Chop a Tree server anti-cheat bans teleports!)
local myTutNow = tostring(lp and lp:GetAttribute("TutorialStep") or "")
if myTutNow ~= "" then
    finishTrade(false, 0, "Selesaikan tutorial manual 1x dulu (step=" .. myTutNow .. ") — auto-teleport dinonaktifkan demi anti-ban")
    return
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
while running and batchNum < 6 and (os.clock() - scriptStart) < 68 do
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
    walkNearReceiver(targetPlayer, 14)

    -- Open trade session (retry request every REQ_COOLDOWN up to 24s)
    tradeOpen = false
    tradeClosed = false
    closeReason = ""
    lastState = nil

    local reqStart = os.clock()
    local nextReqAt = 0
    lastNotifyErr = ""
    local myTut = tostring(lp and lp:GetAttribute("TutorialStep") or "")
    local recTut = tostring(targetPlayer and targetPlayer:GetAttribute("TutorialStep") or "")
    while running and not tradeOpen and (os.clock() - reqStart) < 24 do
        if os.clock() >= nextReqAt then
            nextReqAt = os.clock() + REQ_COOLDOWN
            local distNow = walkNearReceiver(targetPlayer, 3)
            pcall(function() tradeRem:FireServer("request", targetPlayer.UserId) end)
            logEv(string.format(
                "Requested trade with @%s (batch #%d | dist=%s | tut=%s/%s)",
                targetPlayer.Name,
                batchNum,
                tostring(distNow),
                myTut ~= "" and myTut or "done",
                recTut ~= "" and recTut or "done"
            ))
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
