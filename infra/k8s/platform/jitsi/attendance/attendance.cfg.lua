-- Attendance events (#302): Prosody tells the Edurima API who joins and
-- leaves each lecture. Loaded only when both settings exist, so a missing
-- webhook secret never stops lectures; it only stops attendance.
local secret = Lua.os.getenv("JITSI_WEBHOOK_SECRET")
local api = Lua.os.getenv("ATTENDANCE_API_PREFIX")
local domain = Lua.os.getenv("XMPP_DOMAIN")

if secret and secret ~= "" and api and api ~= "" then
    Component("events." .. domain) "event_sync_component"
        muc_component = Lua.os.getenv("XMPP_MUC_DOMAIN")
        breakout_component = "breakout." .. domain
        api_prefix = api
        api_headers = { ["Authorization"] = "Bearer " .. secret }
        -- The API may be restarting for a deploy: keep trying for a minute.
        -- Events carry their own times and the API stores each one once.
        api_retry_count = 20
        api_retry_delay = 3
end
