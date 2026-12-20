"""Online counselling calls on LiveKit, recorded to Cloud Storage only while both people are in the room.

Each session is one LiveKit room (room name = session ID, e.g. "C01-S2"). Recording is controlled by this app:
whenever someone joins or leaves, their browser asks the server to re-check the room (sync_recording), and

  * when the client and the counselor are both in the room, one recording per person is started
    (camera + mic in one MP4, H.264 720p30 + AAC):
        gs://<bucket>/sessions/<session>/live/<start JST yyyymmdd-hhmmss>_<identity>.mp4
    Both files of the same stretch share the start-time prefix. Each also gets a manifest (.json) with
    exact start/end times, used to line the two files up.
  * as soon as either of them is missing, every recording in the room is stopped.
    If they come back, a new pair of files is started.

The room metadata carries {"recording": true|false} so both browsers can show whether recording is on.
Each person's recording uses one of the project's concurrent egress slots (the free Build plan has 2).
"""
import asyncio
import json
from datetime import timedelta

from .config import BUCKET, LIVEKIT_API_KEY, LIVEKIT_API_SECRET, LIVEKIT_EGRESS_GCP_KEY, LIVEKIT_URL


def enabled():
    return bool(LIVEKIT_URL and LIVEKIT_API_KEY and LIVEKIT_API_SECRET)


def recording_enabled():
    return enabled() and bool(LIVEKIT_EGRESS_GCP_KEY and BUCKET)


def _http_url():
    return LIVEKIT_URL.replace("wss://", "https://").replace("ws://", "http://")


class _client:
    """LiveKitAPI with an HTTP session that honours HTTPS_PROXY when one is set (local development)."""

    async def __aenter__(self):
        import aiohttp
        from livekit import api
        self.session = aiohttp.ClientSession(trust_env=True, timeout=aiohttp.ClientTimeout(total=20))
        self.lk = api.LiveKitAPI(_http_url(), LIVEKIT_API_KEY, LIVEKIT_API_SECRET, session=self.session)
        return self.lk

    async def __aexit__(self, *exc):
        await self.session.close()


def token(room, identity, display_name):
    from livekit import api
    return (api.AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET)
            .with_identity(identity).with_name(display_name)
            .with_grants(api.VideoGrants(room_join=True, room=room, can_publish=True, can_subscribe=True,
                                         can_publish_data=True))
            .with_ttl(timedelta(hours=4)).to_jwt())


ROOM = "__room__"


def _file_output(room, identity, tag):
    from livekit import api
    return api.EncodedFileOutput(file_type=api.EncodedFileType.MP4,
                                 filepath=f"sessions/{room}/live/{tag}_{identity}.mp4",
                                 gcp=api.GCPUpload(credentials=LIVEKIT_EGRESS_GCP_KEY, bucket=BUCKET))


async def ensure_room(room):
    """Create the room if it does not exist yet (no automatic recording: see sync_recording)."""
    from livekit import api
    req = api.CreateRoomRequest(name=room, empty_timeout=15 * 60, departure_timeout=5 * 60,
                                max_participants=10)  # 2 people + hidden recorders (each recording joins the room)
    async with _client() as lk:
        await lk.room.create_room(req)


async def sync_recording(room, member_ids, allow_start=True):
    """Make the recordings match who is in the room: record everyone in member_ids while all of them are
    present, stop everything as soon as one is missing. Safe to call any number of times (callers serialise
    it per room with a lock)."""
    from livekit import api
    from .util import now
    want = set(member_ids)
    out = {"recording": False, "present": [], "started": [], "stopped": [], "errors": []}
    async with _client() as lk:
        try:
            ps = (await lk.room.list_participants(api.ListParticipantsRequest(room=room))).participants
        except Exception:
            ps = []  # the room does not exist (yet / any more)
        present = {p.identity for p in ps
                   if p.identity in want and p.state != api.ParticipantInfo.State.DISCONNECTED}
        active = (await lk.egress.list_egress(api.ListEgressRequest(room_name=room, active=True))).items
        running = {}  # identity (or ROOM for the room audio) -> [egress ids]
        for e in active:
            if e.status in (api.EgressStatus.EGRESS_STARTING, api.EgressStatus.EGRESS_ACTIVE):
                kind = e.WhichOneof("request")
                ident = e.participant.identity if kind == "participant" else (ROOM if kind == "room_composite" else "")
                running.setdefault(ident, []).append(e.egress_id)
        record = len(want) >= 2 and want <= present and allow_start and recording_enabled()
        if record:
            tag = now().strftime("%Y%m%d-%H%M%S")
            missing = sorted(want - set(running))
            out["tag"], out["egress"] = tag, {}

            async def start(ident):
                try:
                    info = await lk.egress.start_participant_egress(api.ParticipantEgressRequest(
                        room_name=room, identity=ident, preset=api.EncodingOptionsPreset.H264_720P_30,
                        file_outputs=[_file_output(room, ident, tag)]))
                    out["started"].append(ident)
                    out["egress"][ident] = info.egress_id
                except Exception as e:
                    out["errors"].append(f"{ident}: {str(e)[:200]}")
            await asyncio.gather(*(start(i) for i in missing))  # start both at once so the files line up
            if out["started"] and ROOM not in running:
                # room audio (both voices as mixed by the server): the common clock for lining the two files up.
                # Optional — on LiveKit's free plan (2 recordings at a time) it is refused and the files' own
                # start times are used instead.
                try:
                    info = await lk.egress.start_room_composite_egress(api.RoomCompositeEgressRequest(
                        room_name=room, audio_only=True, file_outputs=[api.EncodedFileOutput(
                            file_type=api.EncodedFileType.OGG, filepath=f"sessions/{room}/live/{tag}_room.ogg",
                            gcp=api.GCPUpload(credentials=LIVEKIT_EGRESS_GCP_KEY, bucket=BUCKET))]))
                    out["ref"] = info.egress_id
                except Exception as e:
                    out["ref_error"] = str(e)[:200]
            stray = [eid for ident, ids in running.items() if ident not in want and ident != ROOM for eid in ids]
        else:
            stray = [eid for ids in running.values() for eid in ids]
        for eid in stray:
            try:
                await lk.egress.stop_egress(api.StopEgressRequest(egress_id=eid))
                out["stopped"].append(eid)
            except Exception as e:
                out["errors"].append(f"stop {eid}: {str(e)[:200]}")
        recorded = (set(running) & want) | set(out["started"])
        out["recording"] = record and want <= recorded
        out["present"] = sorted(present)
        if ps:
            try:
                await lk.room.update_room_metadata(api.UpdateRoomMetadataRequest(
                    room=room, metadata=json.dumps({"recording": out["recording"]})))
            except Exception:
                pass
    return out


async def room_status(room):
    """Who is in the room now and how many recordings are running."""
    from livekit import api
    async with _client() as lk:
        try:
            ps = (await lk.room.list_participants(api.ListParticipantsRequest(room=room))).participants
        except Exception:
            ps = []
        try:
            eg = (await lk.egress.list_egress(api.ListEgressRequest(room_name=room, active=True))).items
        except Exception:
            eg = []
    return {"participants": [{"identity": p.identity, "name": p.name} for p in ps], "recording_tracks": len(eg),
            "recordings": len(eg)}


async def room_activity(room):
    """(people in the room, recordings still running) — processing waits until both are 0/finished."""
    from livekit import api
    async with _client() as lk:
        try:
            ps = (await lk.room.list_participants(api.ListParticipantsRequest(room=room))).participants
        except Exception:
            ps = []
        eg = (await lk.egress.list_egress(api.ListEgressRequest(room_name=room, active=True))).items
    people = [p for p in ps if p.state != api.ParticipantInfo.State.DISCONNECTED and not p.identity.startswith("EG_")]
    return len(people), len(eg)


async def room_recordings(room):
    """Every recording LiveKit made for this room: [{egress_id, kind, identity, status, filename, started_ns, …}]."""
    from livekit import api
    async with _client() as lk:
        items = (await lk.egress.list_egress(api.ListEgressRequest(room_name=room))).items
    out = []
    for e in items:
        kind = e.WhichOneof("request")
        files = list(e.file_results) or ([e.file] if e.HasField("file") else [])
        for f in files:
            out.append({"egress_id": e.egress_id, "kind": "room" if kind == "room_composite" else kind,
                        "identity": e.participant.identity if kind == "participant" else "",
                        "status": api.EgressStatus.Name(e.status), "filename": f.filename,
                        "started_ns": f.started_at or e.started_at, "ended_ns": f.ended_at or e.ended_at,
                        "duration_ns": f.duration, "error": e.error})
    return out
