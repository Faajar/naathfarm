-- Chop a Tree and Grow an Egg — Reusable Read-Only Remote & Module Scanner (Owner Tool)
-- Mengintip daftar RemoteEvent/RemoteFunction di ReplicatedStorage.EggGame.Remotes, ModuleScript EggGame/Shared, dan PlayerGui secara READ-ONLY.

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

local lc = 0
local function logLine(msg)
    if not running then return end
    print("[LOG] " .. tostring(msg))
    lc = lc + 1
    if lc % 12 == 0 then
        task.wait()
    end
end

local function emitChunks(tag, list)
    if #list == 0 then
        logLine(tag .. " (empty)")
        return
    end
    local chunk = {}
    local curLen = #tag + 1
    for _, item in ipairs(list) do
        local s = tostring(item)
        if #chunk > 0 and curLen + #s + 3 > 195 then
            logLine(tag .. " " .. table.concat(chunk, " | "))
            chunk = {}
            curLen = #tag + 1
        end
        table.insert(chunk, s)
        curLen = curLen + #s + 3
    end
    if #chunk > 0 then
        logLine(tag .. " " .. table.concat(chunk, " | "))
    end
end

task.wait(1)

local remotes = {}
for _, d in ipairs(RS:GetDescendants()) do
    if d:IsA("RemoteEvent") or d:IsA("RemoteFunction") or d:IsA("UnreliableRemoteEvent") then
        local tag = d:IsA("RemoteFunction") and "RF" or (d:IsA("UnreliableRemoteEvent") and "URE" or "RE")
        local rel = d:GetFullName():gsub("^ReplicatedStorage%.", "")
        table.insert(remotes, tag .. ":" .. rel)
    end
end
table.sort(remotes)
logLine("[CT_REM_COUNT] total=" .. tostring(#remotes))
emitChunks("[CT_REM]", remotes)

for _, folderName in ipairs({ "EggGame", "Shared" }) do
    local f = RS:FindFirstChild(folderName)
    if f then
        local items = {}
        for _, c in ipairs(f:GetChildren()) do
            table.insert(items, c.Name .. "(" .. c.ClassName .. ":" .. tostring(#c:GetChildren()) .. ")")
        end
        table.sort(items)
        emitChunks("[CT_" .. string.upper(folderName) .. "]", items)
    end
end

if lp then
    local okA, attrs = pcall(function() return lp:GetAttributes() end)
    if okA and type(attrs) == "table" then
        local aList = {}
        for k, v in pairs(attrs) do
            table.insert(aList, tostring(k) .. "=" .. string.sub(tostring(v), 1, 24))
        end
        table.sort(aList)
        emitChunks("[CT_ATTRS]", aList)
    end
end

logLine("[CT_RECON_DONE]")
while running do
    task.wait(1)
end
