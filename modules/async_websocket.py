# ----------------------------------------------------------------------------
#                            => CREDITS <=
# ----------------------------------------------------------------------------
#                 HACK: Developed and maintained by VXNET
#                        ✦ Do not copy code. ✦
#               ✦ Discord: https://discord.gg/HmGHGww2kY ✦
#                      Web: http://lefeu.nvnet.pl
# ----------------------------------------------------------------------------

import time
import json
import websockets
import os
import re
import base64
import random
import tls_client
from datetime import datetime
from threading import Thread
from typing import List, Union, Dict, Tuple, Optional
from enum import Enum, IntEnum
from colorama import init as clinit
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, ConnectionClosedError
import asyncio

from .current_state import State_AutoResponder
from .utils import read_config
from .logger import get_logger

clinit(autoreset=True)

log = get_logger()



class Status(Enum):
    "More information at https://discord.com/developers/docs/topics/gateway-events#activity-object-activity-types"
    ONLINE = "online"  # Online
    DND = "dnd"  # Do Not Disturb
    IDLE = "idle"  # AFK
    INVISIBLE = "invisible"  # Invisible and shown as offline
    OFFLINE = "offline"  # Offline

class Activity(Enum):
    "More information at https://discord.com/developers/docs/topics/gateway-events#activity-object"
    GAME = 0  #   Playing {name}
    STREAMING = 1  #   Streaming {details}
    LISTENING = 2  #   Listening to {name}
    WATCHING = 3  #   Watching {name}
    CUSTOM = 4  #   {emoji} {state} am cool
    COMPETING = 5  #   Competing in {name} World Champions

class OPCodes(Enum):
    "More information at https://discord.com/developers/docs/topics/opcodes-and-status-codes#opcodes-and-status-codes"
    Dispatch = 0  # An event was dispatched.
    Heartbeat = 1  # Fired periodically by the client to keep the connection alive.
    Identify = 2  # Starts a new session during the initial handshake.
    PresenceUpdate = 3  # Update the client's presence.
    VoiceStateUpdate = 4  # Used to join/leave or move between voice channels.
    Resume = 6  # Resume a previous session that was disconnected.
    Reconnect = 7  # You should attempt to reconnect and resume immediately.
    RequestGuildMembers = (
        8  # Request information about offline guild members in a large guild.
    )
    InvalidSession = 9  # The session has been invalidated. You should reconnect and identify/resume accordingly.
    Hello = (
        10  # Sent immediately after connecting, contains the heartbeat_interval to use.
    )
    HeartbeatACK = 11  # Sent in response to receiving a heartbeat to acknowledge that it has been received.
    RequestSoundboardSounds = 31 # 	Request information about soundboard sounds in a set of guilds.

class DiscordIntents(IntEnum):
    "More information at https://discord.com/developers/docs/topics/gateway#gateway-intents"
    GUILDS = 1 << 0
    GUILD_MEMBERS = 1 << 1
    GUILD_MODERATION = 1 << 2
    GUILD_EMOJIS_AND_STICKERS = 1 << 3
    GUILD_INTEGRATIONS = 1 << 4
    GUILD_WEBHOOKS = 1 << 5
    GUILD_INVITES = 1 << 6
    GUILD_VOICE_STATES = 1 << 7
    GUILD_PRESENCES = 1 << 8
    GUILD_MESSAGES = 1 << 9
    GUILD_MESSAGE_REACTIONS = 1 << 10
    GUILD_MESSAGE_TYPING = 1 << 11
    DIRECT_MESSAGES = 1 << 12
    DIRECT_MESSAGE_REACTIONS = 1 << 13
    DIRECT_MESSAGE_TYPING = 1 << 14
    MESSAGE_CONTENT = 1 << 15
    GUILD_SCHEDULED_EVENTS = 1 << 16
    AUTO_MODERATION_CONFIGURATION = 1 << 20
    AUTO_MODERATION_EXECUTION = 1 << 21


class Presence:
    """
    This class is used to manage the presence of a user on Discord.
    It allows you to set the user's online status and activities,
    which are displayed on the user's profile.

    Parameters:
    -----------
    online_status: Status
        An enum value representing the user's online status. This can be one of the predefined Status types, such as Online, Do Not Disturb, Away, Invisible, or Offline.

    Attributes:
    -----------
    online_status: Status
        The current online status of the user.
    activities: List[Activity]
        A list of activities that the user is currently engaged in. Each activity is represented by an Activity object, which contains information such as the name of the activity, its type, and any relevant URLs.

    Methods:
    --------
    addActivity(name: str, activity_type: Activity, url: Optional[str]) -> int
        Adds a new activity to the user's presence. Returns the index of the newly added activity.
    removeActivity(index: int) -> bool
        Removes an activity from the user's presence. Returns True if the activity was removed, False if the index was out of range.
    """

    def __init__(self, online_status: Status) -> None:
        self.online_status: Status = online_status
        self.activities: List[Activity] = []

    async def addActivity(
        self, name: str, activity_type: Activity, url: Optional[str]
    ) -> int:
        """
        Adds a new activity to the user's current presence in Discord.

        Parameters:
        ----------
        name : str
            The displayed name of the activity. This could also be the name of a game
        activity_type : Activity
            An enum value representing the type of activity. This should be one of the predefined Activity types, such as Playing, Streaming, Listening, etc.
        url : Optional[str]
            The URL associated with the activity. This is particularly relevant if the activity_type is Streaming, in which case this URL should be the link to the stream.

        Returns:
        -------
        int
            The index of the newly added activity in the activities list, which can be used to reference or modify the activity later.

        Example:
        -------
        >>> addActivity("Playing Chess", Activity.Playing)
        >>> addActivity("Streaming Art", Activity.Streaming, "http://twitch.tv/example_stream")

        Note:
        ----
        The URL parameter is only used if the activity_type is Streaming; for other activity types, the URL is ignored and can be omitted.

        """

        self.activities.append(
            {
                "name": name,
                "type": activity_type.value,  # The enum value of the activity type
                "url": url if activity_type == Activity.STREAMING else None,
            }
        )
        return len(self.activities) - 1


    async def removeActivity(self, index: int) -> bool:
        """
        Removes an activity to the user's current presence in Discord.

        Parameters
        ----------
        index : int
            The index of the activity to remove.

        Returns
        -------
        bool
            ``True`` if the activity was removed, ``False`` if the index was out of range.

        Example
        -------
        >>> removeActivity(0)
        >>> removeActivity(2)

        """

        if index < 0 or index >= len(self.activities):
            return False
        self.activities.pop(index)
        return True

class DiscordAPI:
    def __init__(self, token: str):
        self.token = token
        self.session = tls_client.Session(client_identifier="chrome_131")
        self.buildnumb = self.get_build_number()  # Get build number one time
        self.update_discord_cookies()

    def get_build_number(self):
        headers = {
            "Accept": "*/*",
            "Accept-Language": "en-GB,en-US;q=0.9,en;q=0.8",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
            "Referer": "https://discord.com/login",
            "Sec-Ch-Ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"macOS"',
            "Sec-Fetch-Dest": "script",
            "Sec-Fetch-Mode": "no-cors",
            "Sec-Fetch-Site": "same-origin",
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        }

        def _extract_asset_files():
            request = self.session.get("https://discord.com/login", headers=headers)
            pattern = r'<script\s+src="([^"]+\.js)"\s+defer>\s*</script>'
            matches = re.findall(pattern, request.text)
            return matches

        try:
            build_number = None
            files = _extract_asset_files()
            for file in files:
                build_url = f"https://discord.com{file}"
                response = self.session.get(build_url, headers=headers)
                if "buildNumber" not in response.text:
                    continue
                else:
                    build_number = response.text.split('build_number:"')[1].split('"')[0]
                    break

            return build_number
        except Exception as e:
            log.warning("Failed to fetch Discord build number: %s", e)
            return None


    def nonce(self) -> str:
        date = datetime.now()
        unixtx = time.mktime(date.timetuple())
        return str((int(unixtx)) * 1000 - 1420070400000)
    

    def update_discord_cookies(self) -> None:
        headers = {
            'accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'accept-language': 'en-US,en;q=0.9',
            'cache-control': 'no-cache',
            'pragma': 'no-cache',
            'priority': 'u=0, i',
            'sec-ch-ua': '"Brave";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Linux"',
            'sec-fetch-dest': 'document',
            'sec-fetch-mode': 'navigate',
            'sec-fetch-site': 'none',
            'sec-fetch-user': '?1',
            'sec-gpc': '1',
            'upgrade-insecure-requests': '1',
            'user-agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
        }
        response = self.session.get('https://discord.com/', headers=headers)
        self.session.cookies.update(response.cookies)

    async def send_message(self, channel_id: int, content: str) -> None:
        URL = f"https://discord.com/api/v9/channels/{channel_id}/messages"

        self.session.headers = {
            'accept': '*/*',
            'accept-language': 'en-US,en;q=0.9',
            'authorization': self.token,
            'cache-control': 'no-cache',
            'content-type': 'application/json',
            'origin': 'https://discord.com',
            'referer': f'https://discord.com/channels/@me/{channel_id}',
            'x-super-properties': self.build_x_super_properties(),
        }

        payload = {
            "mobile_network_type": "unknown",
            "content": content,
            "nonce": self.nonce(),
            "tts": False,
            "flags": 0
        }

        try:
            response = self.session.post(URL, json=payload)
            if response.status_code == 200:
                log.info("Sent reply (%d chars) to channel %s", len(content), channel_id)
            else:
                log.error(
                    "Failed to send reply to channel %s: HTTP %s — %s",
                    channel_id, response.status_code, response.text,
                )
                _record_error(
                    f"Send failed (HTTP {response.status_code}) — see DARconfig/logs.log"
                )
        except Exception as e:
            log.exception("Error sending reply to channel %s: %s", channel_id, e)
            _record_error(f"Send error: {e}")

    def build_x_super_properties(self) -> str:
        props_str = f'{{"os":"Linux","browser":"Chrome","device":"","system_locale":"en-US","browser_user_agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36","browser_version":"131.0.0.0","os_version":"","referrer":"","referring_domain":"","referrer_current":"","referring_domain_current":"","release_channel":"stable","client_build_number":{self.buildnumb},"client_event_source":null,"has_client_mods":false}}'
        props_bytes = props_str.encode()
        props_encrypted = base64.b64encode(props_bytes)
        return props_encrypted.decode()





_TOKEN_PLACEHOLDER = "YOUR ACCOUNT TOKEN HERE"


def _clean_token(raw) -> str:
    """Strip whitespace and accidental surrounding quotes from a pasted token."""
    if not raw:
        return ""
    t = str(raw).strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in ("'", '"'):
        t = t[1:-1].strip()
    return t


def _validate_token(token: str) -> Optional[str]:
    """Return a human-readable problem, or None if the token looks usable.

    Only catches obvious mistakes (empty, placeholder, absurd length). A
    well-formed but invalid/expired token can only be detected by Discord, which
    closes the gateway with code 4004.
    """
    if not token:
        return "No token set — paste your account token on the configuration page."
    if token == _TOKEN_PLACEHOLDER:
        return "Token is still the default placeholder — set your real account token."
    if len(token) > 4096:
        return (f"Token looks malformed: {len(token)} chars (expected ~70-90). "
                "You probably pasted the wrong value.")
    if len(token) < 50:
        return (f"Token looks too short: {len(token)} chars (expected ~70-90). "
                "It may be truncated.")
    return None


def _normalize_usernames(raw) -> List[str]:
    """Build a lowercased allowlist from config.

    Accepts a comma-separated string (what the web UI saves) or a list (if the
    config.json is hand-edited). An empty result means "reply to everyone".
    """
    if not raw:
        return []
    if isinstance(raw, str):
        raw = raw.split(",")
    return [str(u).strip().lstrip("@").lower() for u in raw if str(u).strip()]


def _should_reply_to(author: str, cfg: dict) -> bool:
    """True if the DM author is allowed to receive an auto-reply."""
    allowed = _normalize_usernames(cfg.get("allowed_usernames"))
    if not allowed:
        return True  # No allowlist configured -> reply to everyone
    return author.lower() in allowed


async def _delayed_reply(token: str, channel_id: int, author: str = "") -> None:
    """Wait a random delay, then send the configured response.

    Runs as a detached task so the gateway loop keeps sending heartbeats during
    the (potentially long) wait. Sleeping inline would stall heartbeats and drop
    the connection well before a multi-minute delay elapsed.
    """
    cfg = read_config()["DISCORD_AUTO_RESPONDER"]
    delay_min = float(cfg.get("reply_delay_min_seconds", 0) or 0)
    delay_max = float(cfg.get("reply_delay_max_seconds", delay_min) or delay_min)
    if delay_max < delay_min:
        delay_min, delay_max = delay_max, delay_min

    delay = random.uniform(delay_min, delay_max)
    log.info(
        "Reply to %s on channel %s scheduled in %.0fs (%.1f min)",
        author or "?", channel_id, delay, delay / 60,
    )
    await asyncio.sleep(delay)

    # Re-read so a message edited during the wait is respected.
    cfg = read_config()["DISCORD_AUTO_RESPONDER"]
    log.info("Delay elapsed — sending reply to %s on channel %s", author or "?", channel_id)
    discordapi = DiscordAPI(token)
    await discordapi.send_message(channel_id, cfg["responder_message"])


# Reconnect backoff (seconds). Discord routinely closes the gateway with code
# 1001 and expects a prompt reconnect, so a healthy session reconnects after a
# short fixed delay; repeated pre-auth failures back off exponentially.
_RECONNECT_DELAY = 5
_MAX_RECONNECT_DELAY = 300
_MAX_ERRORS = 30


def _record_error(message: str) -> None:
    """Append to the status error list, keeping only the most recent entries."""
    State_AutoResponder.errors.append(message)
    del State_AutoResponder.errors[:-_MAX_ERRORS]


def _close_code(exc: Exception):
    """Best-effort extraction of a websocket close code from an exception."""
    for attr in ("rcvd", "sent"):
        frame = getattr(exc, attr, None)
        code = getattr(frame, "code", None)
        if code is not None:
            return code
    return getattr(exc, "code", None)


class DiscordWebSocket:
    def __init__(self) -> None:
        self.websocket_instance = None
        self.heartbeat_counter = 0
        self.username: str = None
        self.required_action: str = None
        self.heartbeat_interval: int = None
        self.last_heartbeat: float = None
        self.auth_close_code = None

    async def connect(self):
        # Discord's READY payload for a real user account (full guild / DM /
        # user list) routinely exceeds the websockets default max_size of 1 MiB.
        # Without lifting this cap, a *successful* login is closed with code
        # 1009 the instant READY arrives, which looks like an auth failure.
        self.websocket_instance = await connect(
            "wss://gateway.discord.gg/?v=10&encoding=json",
            max_size=None,
        )

    async def get_heartbeat_interval(self) -> None:
        resp: Dict = json.loads(await self.websocket_instance.recv())
        self.heartbeat_interval = resp["d"]["heartbeat_interval"]

    async def authenticate(self, token: str, rich: Presence) -> Union[Dict, bool]:
        await self.websocket_instance.send(
            json.dumps(
                {
                    "op": OPCodes.Identify.value,  # Operation code for Identify, used to authenticate the client to the server.
                    "d": {
                        "token": token,  # OAuth token used for verifying the client's identity with Discord.
                        "intents": DiscordIntents.DIRECT_MESSAGES
                                    | DiscordIntents.GUILD_MESSAGES
                                    | DiscordIntents.MESSAGE_CONTENT,  # Bitwise combination of intents specifying the types of events the client wants to receive.
                        "properties": {
                            "os": "linux",  # The operating system of the client
                            "browser": "Brave",  # The browser in which the client is running
                            "device": "Desktop",  # Type of device being used
                        },
                        # "presence": {
                        #     "activities": [activity for activity in rich.activities],  # List of activities for rich presence.
                        #     "status": rich.online_status.value,  # The client's online status (e.g., online, idle).
                        #     "since": time.time(),  # UNIX timestamp indicating when the client's status was last set.
                        #     "afk": False,  # Boolean flag indicating whether the client is marked as "away from keyboard" (AFK).
                        # },
                    },
                }
            )
        )
        raw = None
        try:
            raw = await self.websocket_instance.recv()
            resp = json.loads(raw)
            self.username = resp["d"]["user"]["username"]
            self.required_action = resp["d"].get("required_action")
            self.heartbeat_counter += 1
            self.last_heartbeat = time.time()
            return resp
        except Exception as e:
            # A failed IDENTIFY usually means an invalid/expired token: Discord
            # closes with code 4004. Record the close code so the caller can tell
            # a fatal bad-token case apart from a transient drop during login.
            self.auth_close_code = _close_code(e)
            log.error("Authentication failed (close=%s): %s | raw frame: %s",
                      self.auth_close_code, e, raw)
            return False

    async def send_heartbeat(self):
        await self.websocket_instance.send(
            json.dumps({"op": 1, "d": None})  # OPCodes.Heartbeat
        )
        self.heartbeat_counter += 1
        self.last_heartbeat = time.time()

    async def listen(self, token: str, activity: Presence = None) -> str:
        """Connect, authenticate, and process gateway events until disconnected.

        Returns a reconnect decision for the caller:
          "reconnect" — authenticated, then the connection dropped (e.g. 1001);
                        reconnect promptly.
          "retry"     — transient failure before/at authentication; reconnect
                        with backoff.
          "fatal"     — unrecoverable (e.g. 4004 invalid token); stop.
        """
        try:
            await self.connect()
            log.info("Gateway connected")
            await self.get_heartbeat_interval()
            log.debug("Heartbeat interval: %s ms", self.heartbeat_interval)
        except Exception as e:
            log.warning("Failed to connect to Discord gateway: %s", e)
            _record_error(f"Gateway connect failed: {e}")
            return "retry"

        auth_resp = await self.authenticate(token, activity)
        if not auth_resp:
            if self.auth_close_code == 4004:
                _record_error("Authentication failed (invalid/expired token) — see DARconfig/logs.log")
                State_AutoResponder.status = "OFF [AUTH FAILED]"
                return "fatal"
            # Some other close during the handshake (network, 1001, etc.) — retry.
            _record_error("Login interrupted before authentication — retrying")
            return "retry"

        log.info("Authenticated as '%s' (required_action=%s)", self.username, self.required_action)
        if self.required_action:
            # e.g. REQUIRE_VERIFIED_PHONE / AGREEMENTS — the account can connect
            # but Discord will reject message sends until this is resolved.
            log.warning("Account has a pending required_action: %s", self.required_action)
            _record_error(f"Discord required_action: {self.required_action}")

        allowlist = _normalize_usernames(read_config()['DISCORD_AUTO_RESPONDER'].get("allowed_usernames"))
        log.info("Allowlist: %s", allowlist or "(empty — replying to everyone)")

        while True:
            try:
                State_AutoResponder.status = f"OPERATING NORMALLY {self.heartbeat_counter:04}"
                if time.time() - self.last_heartbeat >= self.heartbeat_interval / 1000 - 5:
                    await self.send_heartbeat()

                incoming_message = await self.websocket_instance.recv()
                event_data = json.loads(incoming_message)

                if event_data["op"] == 0 and event_data["t"] == "MESSAGE_CREATE":
                    message_content = event_data["d"]["content"]
                    author = event_data["d"]["author"]["username"]
                    channel_id = event_data["d"]["channel_id"]
                    cfg = read_config()['DISCORD_AUTO_RESPONDER']
                    is_dm = "guild_id" not in event_data["d"]

                    if not is_dm or author == self.username:
                        continue  # Ignore guild messages and our own messages.

                    log.debug("DM from '%s' on channel %s: %r", author, channel_id, message_content)
                    if _should_reply_to(author, cfg):
                        # Schedule the reply after a random delay without blocking
                        # the gateway loop (heartbeats must keep flowing).
                        asyncio.create_task(_delayed_reply(token, channel_id, author))
                    else:
                        log.info("Ignoring DM from '%s' — not in allowlist %s", author, allowlist)
            except ConnectionClosed as e:
                # Routine: Discord asks clients to reconnect (1001) or the link
                # drops. Hand back to the caller to reconnect.
                log.warning("Gateway connection closed (%s) — reconnecting", e)
                _record_error(f"Disconnected: {e}")
                return "reconnect"
            except Exception as e:
                # A single malformed/unexpected event must not kill the session.
                log.exception("Error handling gateway event (skipping): %s", e)
                continue






# Example usage
async def discord_auto_responder():
    State_AutoResponder.status = "LOADING"

    token = read_config()['DISCORD_AUTO_RESPONDER']['token']
    # enable_activities = read_config()['DISCORD_AUTO_RESPONDER']['enable_activities']
    
    # if enable_activities:

    #     presence_config = read_config("./DARconfig/presence.config.json")

    #     activity_types: List[Activity] = [
    #     Activity[x.upper()] for x in presence_config["choose_random_activity_type_from"]
    #     ]
    #     online_statuses: List[Status] = [
    #         Status[x.upper()] for x in presence_config["choose_random_online_status_from"]
    #     ]

    #     online_status = random.choice(online_statuses)
    #     chosen_activity_type = random.choice(activity_types)
    #     url = None

    #     match chosen_activity_type:
    #         case Activity.GAME:
    #             name = presence_config["game"]["name"]

    #         case Activity.STREAMING:
    #             name = presence_config["streaming"]["name"]
    #             url = presence_config["streaming"]["url"]

    #         case Activity.LISTENING:
    #             name = presence_config["listening"]["name"]

    #         case Activity.WATCHING:
    #             name = presence_config["watching"]["name"]

    #         case Activity.CUSTOM:
    #             name = presence_config["custom"]["name"]

    #         case Activity.COMPETING:
    #             name = presence_config["competing"]["name"]

    #     activity = Presence(online_status)
    #     await activity.addActivity(activity_type=chosen_activity_type, name=name, url=url)

    #     State_AutoResponder.status = "LOADED"

    #     socket = DiscordWebSocket()
    #     await socket.listen(token, activity)

    # else:
    token = _clean_token(token)
    problem = _validate_token(token)
    if problem:
        log.error("Token problem: %s", problem)
        State_AutoResponder.errors.append(problem)
        State_AutoResponder.status = "OFF [BAD TOKEN]"
        return

    State_AutoResponder.status = "LOADED"

    # Discord periodically closes the gateway (code 1001) and expects the client
    # to reconnect; networks also drop. Loop with backoff so the responder
    # survives reconnects. Only a fatal condition (e.g. bad token) stops it.
    # Pending delayed replies are independent tasks and survive reconnects.
    delay = _RECONNECT_DELAY
    while True:
        socket = DiscordWebSocket()
        result = await socket.listen(token)

        if result == "fatal":
            log.error("Responder stopped: unrecoverable condition (see DARconfig/logs.log).")
            return

        if result == "reconnect":
            delay = _RECONNECT_DELAY  # healthy session ended; reconnect promptly

        log.info("Reconnecting in %ds ...", delay)
        State_AutoResponder.status = f"RECONNECTING ({delay}s)"
        await asyncio.sleep(delay)

        if result == "retry":
            delay = min(delay * 2, _MAX_RECONNECT_DELAY)  # back off on repeated failures
        
        
if __name__ == "__main__":
    asyncio.run(discord_auto_responder())