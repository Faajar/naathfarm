-- ============================================================================
-- NaathFarm — Chop a Tree and Grow an Egg Trade Receiver (Banker / Mule) v1.0
-- Joins quiet public server (or target JobId / Private Server), reports JobId +
-- UserId to Master via [TRADE_READY], and auto-accepts + auto-readies incoming
-- trades over ReplicatedStorage.EggGame.Remotes.Trade.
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
local ALLOWED = CFG.allowed_usernames or {}
local ALLOWED_SET = {}
for _, name in ipairs(ALLOWED) do
    ALLOWED_SET[tostring(name):lower()] = true
end
local ALLOW_ANY = (#ALLOWED == 0)

local function esc(s)
    return tostring(s or ""):gsub("\\", "\\\\"):gsub('"', '\\"'):gsub("\n", " "):gsub("\r", "")
end

local function logEv(msg)
    print("[TRADE_EVENT] " .. tostring(msg))
end

local function emitReady()
    if not lp then
        lp = Players.LocalPlayer
    end
    local uid = lp and lp.UserId or 0
    local uname = lp and lp.Name or ""
    local jid = tostring(game.JobId or "")
    local char = lp and lp.Character
    local hrp = char and char:FindFirstChild("HumanoidRootPart")
    local posJson = ""
    if hrp then
        local p = hrp.Position
        posJson = string.format(',"pos":[%.1f,%.1f,%.1f]', p.X, p.Y, p.Z)
    end
    local payload = string.format(
        '{"role":"receiver","user_id":%d,"username":"%s","job_id":"%s"%s}',
        uid,
        esc(uname),
        esc(jid),
        posJson
    )
    print("[TRADE_READY] " .. payload)
    print(string.format(
        '[TRACKSTATS] {"primary":"ChopTree Banker Ready","secondary":"%s","activity":"Waiting for Senders"}',
        jid ~= "" and ("Job " .. jid:sub(1, 8)) or "Connected"
    ))
end

local function waitForTradeRemote(timeoutSec)
    local deadline = os.clock() + (timeoutSec or 15)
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

local tradeRem = waitForTradeRemote(20)
if not tradeRem then
    logEv("ERROR: EggGame.Remotes.Trade not found!")
end

local inTrade = false
local readySent = false
local partnerUid = 0
local partnerName = ""
local lastTradeActivityAt = 0
local lastOfferSummary = ""

local function summarizeOffer(tbl)
    if type(tbl) ~= "table" then
        return "empty"
    end
    local parts = {}
    local pts = math.floor(tonumber(tbl.points) or 0)
    local choco = math.floor(tonumber(tbl.chocolate) or 0)
    local nEggs = type(tbl.eggs) == "table" and #tbl.eggs or 0
    local nPets = type(tbl.pets) == "table" and #tbl.pets or 0
    local nFruits = type(tbl.fruits) == "table" and #tbl.fruits or 0
    if pts > 0 then table.insert(parts, tostring(pts) .. " P") end
    if choco > 0 then table.insert(parts, tostring(choco) .. " Choco") end
    if nEggs > 0 then table.insert(parts, tostring(nEggs) .. " Eggs") end
    if nPets > 0 then table.insert(parts, tostring(nPets) .. " Pets") end
    if nFruits > 0 then table.insert(parts, tostring(nFruits) .. " Fruits") end
    return #parts > 0 and table.concat(parts, " + ") or "0 items"
end

local function resolveName(uid)
    local p = uid and uid > 0 and Players:GetPlayerByUserId(uid)
    if p then
        return p.Name
    end
    return uid and uid > 0 and tostring(uid) or "sender"
end

local function handleTradeEvent(kind, a, _b)
    if not running then return end
    local op = tostring(kind or "")
    local data = type(a) == "table" and a or nil
    if type(kind) == "table" then
        op = tostring(kind.kind or kind.op or kind.event or kind.type or "")
        data = kind
    end

    if op == "requested" or op == "request" then
        local fromUid = tonumber(data and (data.userId or data.fromId or data.from or data.partner) or a) or 0
        if fromUid <= 0 then return end
        local fromName = resolveName(fromUid)
        if inTrade then
            logEv("Busy in trade with " .. (partnerName ~= "" and partnerName or "partner") .. "; sender " .. fromName .. " will retry")
            return
        end
        if ALLOW_ANY or ALLOWED_SET[fromName:lower()] or ALLOWED_SET[tostring(fromUid)] then
            logEv("Accepting trade request from @" .. fromName .. " (UID " .. tostring(fromUid) .. ")")
            task.spawn(function()
                task.wait(0.35)
                if not running or inTrade then return end
                pcall(function() tradeRem:FireServer("answer", fromUid, true) end)
                task.wait(0.65)
                if running and not inTrade then
                    pcall(function() tradeRem:FireServer("answer", true) end)
                end
            end)
        else
            logEv("Ignored trade from non-whitelisted player: @" .. fromName)
            pcall(function() tradeRem:FireServer("answer", fromUid, false) end)
        end

    elseif op == "state" or op == "open" or op == "update" then
        local st = data or {}
        inTrade = true
        lastTradeActivityAt = os.clock()
        local pUid = tonumber(st.partner) or partnerUid
        if pUid and pUid > 0 then
            partnerUid = pUid
            partnerName = resolveName(pUid)
        end
        local themReady = (st.readyTheirs == true)
        local meReady = (st.readyMine == true)
        lastOfferSummary = summarizeOffer(st.theirs)

        if not meReady then
            readySent = false
        end
        if themReady and not meReady and not readySent then
            readySent = true
            local snapSummary = lastOfferSummary
            local snapPartner = partnerName ~= "" and partnerName or "sender"
            task.spawn(function()
                task.wait(0.35)
                if not running or not inTrade then return end
                local ok = pcall(function() tradeRem:FireServer("ready", true) end)
                logEv("Banker READY for @" .. snapPartner .. " (" .. snapSummary .. ", ok=" .. tostring(ok) .. ")")
            end)
        end

    elseif op == "closed" or op == "done" or op == "declined" or op == "failed" then
        local reason = type(a) == "string" and a or (data and tostring(data.reason or data.status or op) or op)
        logEv("Trade closed with @" .. (partnerName ~= "" and partnerName or "sender") .. " (" .. tostring(reason) .. " | " .. (lastOfferSummary ~= "" and lastOfferSummary or "-") .. ")")
        inTrade = false
        readySent = false
        partnerUid = 0
        partnerName = ""
        lastOfferSummary = ""
    else
        logEv("Trade event [" .. op .. "] arg=" .. tostring(a))
    end
end

if tradeRem then
    tradeRem.OnClientEvent:Connect(handleTradeEvent)
end
local egNotify = RS:FindFirstChild("EggGame") and RS.EggGame:FindFirstChild("Remotes") and RS.EggGame.Remotes:FindFirstChild("Notify")
if egNotify and egNotify:IsA("RemoteEvent") then
    egNotify.OnClientEvent:Connect(function(a1, a2)
        if running then
            logEv("Game Notify: " .. tostring(a1) .. (a2 ~= nil and (" | " .. tostring(a2)) or ""))
        end
    end)
end

-- Wait for LocalPlayer + JobId + DataStore attributes (TimePoints loads together with TutorialStep; PlotId loads earlier!)
local settleStart = os.clock()
while running and os.clock() - settleStart < 18 do
    if not lp then lp = Players.LocalPlayer end
    if lp and lp.UserId > 0 and tostring(game.JobId or "") ~= ""
        and lp:GetAttribute("TimePoints") ~= nil then
        break
    end
    task.wait(0.4)
end
task.wait(1.0)

-- Walk-Only Auto-Tutorial (ZERO teleports — anti-ban safe) if Banker has not finished tutorial yet
local tut = tostring(lp and lp:GetAttribute("TutorialStep") or "")
if tut ~= "" and type(NAATH_CHOPTREE_AUTO_TUTORIAL) == "function" then
    logEv("Banker tutorial belum selesai (step=" .. tut .. ") — menjalankan Walk-Only Auto-Tutorial (zero teleport)...")
    local okTut, tutRes, tutReason = pcall(
        NAATH_CHOPTREE_AUTO_TUTORIAL,
        logEv,
        135,
        function() return running end
    )
    tut = tostring(lp and lp:GetAttribute("TutorialStep") or "")
    if not okTut or not tutRes or tut ~= "" then
        logEv("WARNING: Banker tutorial belum tuntas (" .. tostring(okTut and tutReason or tutRes) .. ", step=" .. tut .. ").")
    end
elseif tut ~= "" then
    logEv("WARNING: Banker tutorial belum selesai (step=" .. tut .. ") — helper walk-only tidak tersedia.")
end

emitReady()
local tOff = tostring(lp and lp:GetAttribute("TradeOff") or false)
logEv("ChopTree Banker online as @" .. tostring(lp and lp.Name) .. " (UID " .. tostring(lp and lp.UserId) .. ") in Job " .. tostring(game.JobId) .. " | TutorialStep=" .. (tut ~= "" and tut or "done") .. " | TradeOff=" .. tOff)

-- Keep alive + deadlock guard if a trade hangs > 40s
local lastEmitAt = os.clock()
while running do
    task.wait(1)
    local now = os.clock()
    if inTrade and lastTradeActivityAt > 0 and (now - lastTradeActivityAt) > 40 then
        logEv("Trade stalled >40s with @" .. (partnerName ~= "" and partnerName or "sender") .. " — canceling cleanly")
        if tradeRem then
            pcall(function() tradeRem:FireServer("cancel") end)
        end
        inTrade = false
        readySent = false
        partnerUid = 0
        partnerName = ""
    end
    if now - lastEmitAt >= 12 then
        lastEmitAt = now
        emitReady()
    end
end
