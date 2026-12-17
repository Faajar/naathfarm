-- ============================================================================
-- NaathFarm — Chop a Tree Tutorial Safety Guard
-- Automated teleport-based tutorial completion is intentionally disabled
-- because Chop a Tree's server anti-cheat permanently bans rapid teleports.
-- Complete the ~60s tutorial manually once per account to unlock Trade safely.
-- ============================================================================

NAATH_CHOPTREE_AUTO_TUTORIAL = function(logFn, _maxSeconds, _isRunningFn)
    local Players = game:GetService("Players")
    local lp = Players.LocalPlayer
    local step = tostring(lp and lp:GetAttribute("TutorialStep") or "")
    if step == "" then
        return true, "already_done"
    end
    local msg = "Auto-Tutorial disabled for anti-ban safety (step=" .. step .. "); finish tutorial manually once."
    if type(logFn) == "function" then
        pcall(logFn, msg)
    else
        print("[LOG] [CT_TUT] " .. msg)
    end
    return false, "manual_required:" .. step
end
