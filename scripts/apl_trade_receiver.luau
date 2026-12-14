-- ============================================================================
-- NaathFarm — Anime Pixel Legends Trade Receiver (Bank / Mule) v1.0
-- Joins quiet public server (or target JobId), reports JobId + UserId to Master,
-- and auto-accepts + auto-readies incoming trades from allowed fleet accounts.
-- ============================================================================
local Players = game:GetService("Players")
local RS = game:GetService("ReplicatedStorage")
local HttpService = game:GetService("HttpService")
local lp = Players.LocalPlayer

local CFG = NAATH_TRADE_CONFIG or {}
local ALLOWED = CFG.allowed_usernames or {}
local ALLOWED_SET = {}
for _, name in ipairs(ALLOWED) do
    ALLOWED_SET[tostring(name):lower()] = true
end
local ALLOW_ANY = (#ALLOWED == 0)

local function logEv(msg)
    print("[TRADE_EVENT] " .. tostring(msg))
end

local function emitReady()
    local uid = lp and lp.UserId or 0
    local uname = lp and lp.Name or ""
    local jid = tostring(game.JobId or "")
    local payload = string.format(
        '{"role":"receiver","user_id":%d,"username":"%s","job_id":"%s"}',
        uid,
        uname:gsub('"', '\\"'),
        jid:gsub('"', '\\"')
    )
    print("[TRADE_READY] " .. payload)
    print(string.format(
        '[TRACKSTATS] {"primary":"Trade Receiver Ready","secondary":"%s","activity":"Waiting for Senders"}',
        jid ~= "" and ("Job " .. jid:sub(1, 8)) or "Connected"
    ))
end

local Remotes = RS:WaitForChild("Remotes", 12)
local function safeInvoke(name, ...)
    local rf = Remotes and Remotes:FindFirstChild(name)
    if not rf or not rf:IsA("RemoteFunction") then return false, "no_remote" end
    return pcall(rf.InvokeServer, rf, ...)
end
local function safeFire(name, ...)
    local re = Remotes and Remotes:FindFirstChild(name)
    if not re or not re:IsA("RemoteEvent") then return false end
    return pcall(re.FireServer, re, ...)
end

-- Wake server replication cleanly
task.spawn(function()
    local rep = RS:WaitForChild("__ReplicatorInternal", 8)
    if rep then
        task.wait(0.6)
        for _, ch in ipairs(rep:GetDescendants()) do
            if ch:IsA("RemoteEvent") then pcall(ch.FireServer, ch) end
        end
    end
    safeFire("Ready")
end)

local inTrade = false
local readySent = false
local partnerName = ""

local function handleTradeEvent(a1, a2)
    local op, data
    if type(a1) == "table" then
        op = a1.op or a1.event or a1.kind or a1.type or a1[1]
        data = a1
    else
        op = tostring(a1 or "")
        data = type(a2) == "table" and a2 or {}
    end

    if op == "request" then
        local fromId = tonumber(data.fromId or data.id or data.userId or a2)
        local fromName = tostring(data.from or data.name or "")
        if not fromId then return end
        if inTrade then
            logEv("Busy in trade, queuing request from " .. fromName)
            return
        end
        if ALLOW_ANY or ALLOWED_SET[fromName:lower()] or ALLOWED_SET[tostring(fromId)] then
            task.spawn(function()
                task.wait(0.4)
                local ok, res = safeInvoke("Trade", "yes", fromId)
                if ok and (type(res) ~= "table" or res.ok ~= false) then
                    inTrade = true
                    readySent = false
                    partnerName = fromName ~= "" and fromName or tostring(fromId)
                    logEv("Accepted trade from " .. partnerName)
                end
            end)
        else
            logEv("Ignored trade from unknown player: " .. fromName)
            safeInvoke("Trade", "no", fromId)
        end

    elseif op == "open" or op == "update" then
        inTrade = true
        local themReady = (data.themReady == true)
        local theirOffer = data.theirs or data.them
        local hasItems = false
        if type(theirOffer) == "table" then
            for _, v in pairs(theirOffer) do
                if type(v) == "table" and next(v) ~= nil then hasItems = true; break end
                if type(v) == "number" and v > 0 then hasItems = true; break end
            end
        end
        if themReady and not readySent then
            readySent = true
            task.spawn(function()
                task.wait(0.4)
                local ok = safeInvoke("Trade", "ready")
                logEv("Receiver pressed READY for " .. partnerName .. " (ok=" .. tostring(ok) .. ")")
            end)
        elseif hasItems and not readySent and data.youReady == false and themReady then
            readySent = true
            safeInvoke("Trade", "ready")
        end

    elseif op == "done" then
        logEv("Trade DONE with " .. (partnerName ~= "" and partnerName or "sender"))
        inTrade = false
        readySent = false
        partnerName = ""

    elseif op == "closed" or op == "declined" or op == "failed" then
        logEv("Trade ended (" .. tostring(op) .. ") with " .. (partnerName ~= "" and partnerName or "sender"))
        inTrade = false
        readySent = false
        partnerName = ""
    end
end

local tradeEv = Remotes and Remotes:WaitForChild("TradeEv", 10)
if tradeEv and tradeEv:IsA("RemoteEvent") then
    tradeEv.OnClientEvent:Connect(handleTradeEvent)
end

-- Wait briefly for JobId & LocalPlayer to settle, then broadcast readiness
task.wait(2.5)
emitReady()
logEv("Receiver online as " .. tostring(lp and lp.Name) .. " (UID " .. tostring(lp and lp.UserId) .. ") in Job " .. tostring(game.JobId))

while true do
    task.wait(12)
    emitReady()
end
