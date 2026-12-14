-- ============================================================================
-- NaathFarm — Anime Pixel Legends Trade Sender (Farmer -> Receiver) v1.0
-- Joins Receiver's JobId, decodes PlayerData (Pure-Remote ~45 MB RAM),
-- offers matching items while protecting active team/worn gear/equipped pet,
-- completes trade, and emits [TRADE_DONE] so Master resumes farming automatically.
-- ============================================================================
local Players = game:GetService("Players")
local RS = game:GetService("ReplicatedStorage")
local lp = Players.LocalPlayer

local CFG = NAATH_TRADE_CONFIG or {}
local RECEIVER_UID = tonumber(CFG.receiver_user_id) or 0
local RECEIVER_NAME = tostring(CFG.receiver_username or "")
local FILTERS = CFG.filters or {}
local PROTECT_TEAM = (FILTERS.protect_team ~= false)

local function esc(s)
    return tostring(s or ""):gsub("\\", "\\\\"):gsub('"', '\\"'):gsub("\n", " "):gsub("\r", "")
end

local function logEv(msg)
    print("[TRADE_EVENT] " .. tostring(msg))
end

local function finishTrade(ok, sentCount, summary)
    print(string.format(
        '[TRADE_DONE] {"ok":%s,"sent":%d,"summary":"%s"}',
        ok and "true" or "false",
        math.floor(tonumber(sentCount) or 0),
        esc(summary)
    ))
    print(string.format(
        '[TRACKSTATS] {"primary":"Trade %s","secondary":"%d items","activity":"%s"}',
        ok and "Done" or "Failed",
        math.floor(tonumber(sentCount) or 0),
        esc(summary)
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

-- Official rarity tables (RS.Shared verified)
local HERO_RARITY = {}
local function _reg(rar, csv) for id in string.gmatch(csv, "[^,]+") do HERO_RARITY[id] = rar end end
_reg("Mythic", "antimagic,ashknight,elias,firefoot,flamemask,hawk,herohunter,knight,overseer,pride,shadow,sorcerer,swordsman,tempest,windspirit")
_reg("Secret", "despair,finalmoonfang,herox,lioness,moonfang")
_reg("Divine", "soulking")

local PET_RARITY_NUM = {
    pet_duck = 1, pet_cat = 1, pet_pup = 1, pet_hound = 1, pet_skycat = 1, pet_saw = 1, pet_twintail = 1, pet_sage = 1,
    pet_moon = 2, pet_pig = 2, pet_toad = 2,
    pet_bison = 3, pet_monkey = 3, pet_wolf = 3,
    pet_bj_fox = 4, pet_bj_ox = 4, pet_wheel = 4, pet_bj_sand = 4, pet_bj_horse = 4, pet_bj_turtle = 4,
    pet_fox = 4, pet_bj_ape = 4, pet_bj_slug = 4, pet_bj_beetle = 4, pet_bj_cat = 4,
    pet_bj_ten = 5, pet_queen = 5,
    pet_dragon = 6,
}

-- Full Binary Replicator Decoder (with 0x10 empty table support)
local directData = { _synced = false }
local function decodeValue(buf, pos, blen, depth)
    if pos >= blen or depth > 16 then return nil, blen end
    local tag = buffer.readu8(buf, pos); pos += 1
    if tag == 0x00 then return nil, pos
    elseif tag == 0x01 then return false, pos
    elseif tag == 0x02 then return true, pos
    elseif tag == 0x03 then return buffer.readu8(buf, pos), pos + 1
    elseif tag == 0x04 then return buffer.readi8(buf, pos), pos + 1
    elseif tag == 0x05 then return buffer.readu16(buf, pos), pos + 2
    elseif tag == 0x06 then return buffer.readi16(buf, pos), pos + 2
    elseif tag == 0x07 then return buffer.readu32(buf, pos), pos + 4
    elseif tag == 0x08 then return buffer.readi32(buf, pos), pos + 4
    elseif tag == 0x09 then return buffer.readf64(buf, pos), pos + 8
    elseif tag == 0x0a then return buffer.readf32(buf, pos), pos + 4
    elseif tag == 0x0b then local n = buffer.readu8(buf, pos); pos += 1; return buffer.readstring(buf, pos, n), pos + n
    elseif tag == 0x0c then local n = buffer.readu32(buf, pos); pos += 4; return buffer.readstring(buf, pos, n), pos + n
    elseif tag == 0x10 then return {}, pos
    elseif tag == 0x11 then
        local n = buffer.readu32(buf, pos); pos += 4
        local arr = {}
        for i = 1, math.min(n, 4000) do
            if pos >= blen then break end
            local v; v, pos = decodeValue(buf, pos, blen, depth + 1); arr[i] = v
        end
        return arr, pos
    elseif tag == 0x12 then
        local n = buffer.readu8(buf, pos); pos += 1
        local arr = {}
        for i = 1, n do
            if pos >= blen then break end
            local v; v, pos = decodeValue(buf, pos, blen, depth + 1); arr[i] = v
        end
        return arr, pos
    elseif tag == 0x15 then
        local map, guard = {}, 0
        while pos < blen and guard < 6000 do
            guard += 1
            if buffer.readu8(buf, pos) == 0xff then pos += 1; break end
            local k, v
            k, pos = decodeValue(buf, pos, blen, depth + 1)
            if pos >= blen then break end
            v, pos = decodeValue(buf, pos, blen, depth + 1)
            if k ~= nil then map[k] = v end
        end
        return map, pos
    end
    return nil, blen
end

task.spawn(function()
    local rep = RS:WaitForChild("__ReplicatorInternal", 10)
    if rep then
        for _, ch in ipairs(rep:GetDescendants()) do
            if ch:IsA("RemoteEvent") then
                ch.OnClientEvent:Connect(function(a1)
                    if type(a1) == "buffer" and buffer.len(a1) >= 200 then
                        local root, _ = decodeValue(a1, 0, buffer.len(a1), 0)
                        if type(root) == "table" then
                            for _, op in ipairs(root) do
                                if type(op) == "table" and op[3] == "PlayerData" and type(op[4]) == "table" then
                                    for k, v in pairs(op[4]) do directData[k] = v end
                                    directData._synced = true
                                end
                            end
                        end
                    end
                end)
            end
        end
        task.wait(0.6)
        for _, ch in ipairs(rep:GetDescendants()) do
            if ch:IsA("RemoteEvent") then pcall(ch.FireServer, ch) end
        end
    end
    safeFire("Ready")
end)

-- Trade state machine
local tradeOpen = false
local tradeDone = false
local tradeFailedReason = nil
local senderReadyConfirmed = false

local tradeEv = Remotes and Remotes:WaitForChild("TradeEv", 10)
if tradeEv and tradeEv:IsA("RemoteEvent") then
    tradeEv.OnClientEvent:Connect(function(a1, a2)
        local op, d
        if type(a1) == "table" then
            op = a1.op or a1.event or a1.kind or a1[1]
            d = a1
        else
            op = tostring(a1 or "")
            d = type(a2) == "table" and a2 or {}
        end
        if op == "open" then
            tradeOpen = true
        elseif op == "update" then
            tradeOpen = true
            local youTbl = type(d.you) == "table" and d.you or nil
            if d.youReady == true or (youTbl ~= nil and youTbl.ready == true) then
                senderReadyConfirmed = true
            end
        elseif op == "done" then
            tradeDone = true
        elseif op == "declined" or op == "closed" or op == "failed" then
            tradeFailedReason = tostring(d.msg or op)
        end
    end)
end

-- Wait up to 12s for PlayerData sync
local tWait = os.clock()
while not directData._synced and (os.clock() - tWait) < 12 do
    task.wait(0.4)
end

if not directData._synced then
    finishTrade(false, 0, "Failed to sync PlayerData")
    return
end

-- Wait briefly for server PolicyService async init (initial snapshot has tradeOk=false before async update)
task.wait(2.0)

-- Build protected sets (active team + worn gear + equipped pet)
local teamSet = {}
if PROTECT_TEAM and type(directData.team) == "table" then
    for _, hid in ipairs(directData.team) do teamSet[tostring(hid)] = true end
end
local wornGear = {}
if PROTECT_TEAM and type(directData.equip) == "table" then
    for _, slots in pairs(directData.equip) do
        if type(slots) == "table" then
            for _, gid in pairs(slots) do wornGear[tostring(gid)] = true end
        end
    end
end
local curPetId = PROTECT_TEAM and tostring(directData.petId or "") or ""

-- Collect matching items to offer
local offers = {}
local counts = { units = 0, gear = 0, pets = 0, stacks = 0 }

-- 1. Secret / Mythic Units (extra copies or unprotected)
if (FILTERS.secret_units or FILTERS.mythic_units) and type(directData.owned) == "table" then
    for hid, val in pairs(directData.owned) do
        local rar = HERO_RARITY[tostring(hid):lower()] or "Rare"
        local want = (FILTERS.secret_units and (rar == "Secret" or rar == "Divine")) or (FILTERS.mythic_units and rar == "Mythic")
        if want and not teamSet[tostring(hid)] then
            local qty = type(val) == "number" and math.floor(val) or 1
            if qty >= 1 then
                table.insert(offers, { kind = "char", key = tostring(hid), cat = "units" })
            end
        end
    end
end

-- 2. Secret / Divine Gear (r >= 6) & Mythic Gear (r == 5)
local wantSecretGear = FILTERS.secret_divine_gear or FILTERS.divine_mythic_gear
local wantMythicGear = FILTERS.mythic_gear or FILTERS.divine_mythic_gear
if (wantSecretGear or wantMythicGear) and type(directData.gear) == "table" then
    for gid, gv in pairs(directData.gear) do
        if type(gv) == "table" and not wornGear[tostring(gid)] and not gv.lk then
            local r = tonumber(gv.r) or 1
            local want = (wantSecretGear and r >= 6) or (wantMythicGear and r == 5)
            if want then
                table.insert(offers, { kind = "gear", key = tostring(gid), cat = "gear" })
            end
        end
    end
end

-- 3. Legendary+ / Shiny Pets
if (FILTERS.legendary_pets or FILTERS.shiny_pets) and type(directData.petBag) == "table" then
    for pid, pv in pairs(directData.petBag) do
        if tostring(pid) ~= curPetId and type(pv) == "table" and not pv.lk then
            local r = PET_RARITY_NUM[tostring(pv.k)] or 1
            local isShiny = (tonumber(pv.sh) or 0) > 0
            if (FILTERS.legendary_pets and r >= 4) or (FILTERS.shiny_pets and isShiny) then
                table.insert(offers, { kind = "pet", key = tostring(pid), cat = "pets" })
            end
        end
    end
end

-- 4. Stackables: Pet Eggs, Beast Eggs, WB Bags, Mythic Tokens
local function addStack(flag, fieldName, tradeKey)
    if not flag then return end
    local n = math.floor(tonumber(rawget(directData, fieldName)) or 0)
    if n > 0 then
        table.insert(offers, { kind = "egg", key = tradeKey, qty = n, cat = "stacks" })
    end
end
addStack(FILTERS.pet_eggs, "petEggs", "egg")
addStack(FILTERS.beast_eggs, "beastEggs", "beast")
addStack(FILTERS.wb_bags, "wbBags", "wbbag")
addStack(FILTERS.mythic_tokens, "mythicTokens", "mtoken")

if #offers == 0 then
    logEv("No matching items to transfer.")
    finishTrade(true, 0, "Nothing to transfer")
    return
end

-- Resolve Receiver UserId in current server if needed
local targetUid = RECEIVER_UID
if targetUid <= 0 and #RECEIVER_NAME > 0 then
    for _, pl in ipairs(Players:GetPlayers()) do
        if pl.Name:lower() == RECEIVER_NAME:lower() then
            targetUid = pl.UserId
            break
        end
    end
end

if targetUid <= 0 then
    finishTrade(false, 0, "Receiver not found in server")
    return
end

-- Ask Receiver to trade (retry up to 4 times in case Receiver is finishing another sender)
logEv("Requesting trade with Receiver UID " .. tostring(targetUid) .. " (" .. #offers .. " offers)...")
for attempt = 1, 4 do
    tradeFailedReason = nil
    local ok, res = safeInvoke("Trade", "ask", targetUid)
    if ok and (type(res) ~= "table" or res.ok ~= false) then
        local w0 = os.clock()
        while not tradeOpen and not tradeFailedReason and (os.clock() - w0) < 12 do
            task.wait(0.3)
        end
        if tradeOpen then break end
    elseif type(res) == "table" and res.msg then
        tradeFailedReason = tostring(res.msg)
        logEv("Trade ask rejected: " .. tradeFailedReason)
    end
    task.wait(2.5)
end

if not tradeOpen then
    finishTrade(false, 0, "Receiver did not accept (" .. tostring(tradeFailedReason or "timeout") .. ")")
    return
end

-- Add items to trade window (cap 24 items per trade for safety)
local addedTotal = 0
local rejectMsgs = {}
for _, item in ipairs(offers) do
    if addedTotal >= 24 then break end
    local ok, res
    if item.kind == "egg" then
        ok, res = safeInvoke("Trade", "add", "egg", item.key, item.qty)
    else
        ok, res = safeInvoke("Trade", "add", item.kind, item.key)
    end
    if ok and (type(res) ~= "table" or res.ok ~= false) then
        addedTotal += (item.kind == "egg" and item.qty or 1)
        counts[item.cat] = (counts[item.cat] or 0) + (item.kind == "egg" and item.qty or 1)
    else
        local reason = (type(res) == "table" and res.msg) and tostring(res.msg) or tostring(res)
        if #rejectMsgs < 3 then
            table.insert(rejectMsgs, item.key .. "=" .. reason)
        end
        logEv("Server rejected " .. tostring(item.key) .. ": " .. reason)
    end
    task.wait(0.25)
end

if addedTotal == 0 then
    safeInvoke("Trade", "cancel")
    local detail = #rejectMsgs > 0 and (" (" .. table.concat(rejectMsgs, "; ") .. ")") or ""
    finishTrade(true, 0, "No tradeable items accepted" .. detail)
    return
end

-- Press READY and wait for countdown completion
task.wait(0.4)
local rOk, rRes = safeInvoke("Trade", "ready", true)
if not rOk or (type(rRes) == "table" and rRes.ok == false) then
    safeInvoke("Trade", "ready")
end
logEv("Pressed READY with " .. addedTotal .. " items. Waiting for completion...")

local tEnd = os.clock()
local retriedReady = false
while not tradeDone and not tradeFailedReason and (os.clock() - tEnd) < 25 do
    if not senderReadyConfirmed and not retriedReady and (os.clock() - tEnd) > 2.5 then
        retriedReady = true
        safeInvoke("Trade", "ready", true)
    end
    task.wait(0.3)
end

if tradeDone then
    local parts = {}
    if counts.units > 0 then table.insert(parts, counts.units .. " units") end
    if counts.gear > 0 then table.insert(parts, counts.gear .. " gear") end
    if counts.pets > 0 then table.insert(parts, counts.pets .. " pets") end
    if counts.stacks > 0 then table.insert(parts, counts.stacks .. " eggs/bags") end
    local summary = #parts > 0 and table.concat(parts, ", ") or (addedTotal .. " items")
    logEv("Trade completed! Sent: " .. summary)
    finishTrade(true, addedTotal, summary)
else
    safeInvoke("Trade", "cancel")
    finishTrade(false, 0, "Trade did not finish: " .. tostring(tradeFailedReason or "timeout"))
end
