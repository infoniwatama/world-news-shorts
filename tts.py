"""VOICEVOX 日本語TTS"""
import json
import sys
from pathlib import Path
from urllib.parse import urlencode

import requests

import config


def voicevox_alive() -> bool:
    try:
        r = requests.get(f"{config.VOICEVOX_HOST}/version", timeout=2)
        return r.status_code == 200
    except Exception:
        return False


def _strip_markup(text: str) -> str:
    """**強調** マーカーを除去（音声合成用）"""
    import re
    return re.sub(r"\*\*([^*]+?)\*\*", r"\1", text).strip()


def synth_one(text: str, out_path: Path, speaker: int | None = None) -> float:
    text = _strip_markup(text)
    sp = speaker if speaker is not None else config.VOICEVOX_SPEAKER_ID

    # audio_query
    q = requests.post(
        f"{config.VOICEVOX_HOST}/audio_query?{urlencode({'text': text, 'speaker': sp})}",
        timeout=30,
    )
    q.raise_for_status()
    query = q.json()
    query["speedScale"] = config.VOICEVOX_SPEED
    query["pitchScale"] = config.VOICEVOX_PITCH
    query["intonationScale"] = config.VOICEVOX_INTONATION

    # synthesis
    s = requests.post(
        f"{config.VOICEVOX_HOST}/synthesis?speaker={sp}",
        headers={"Content-Type": "application/json"},
        data=json.dumps(query),
        timeout=120,
    )
    s.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(s.content)

    # 実際の長さを返す
    import wave
    with wave.open(str(out_path)) as w:
        return w.getnframes() / w.getframerate()


def synthesize_all(script: dict, run_dir: Path) -> dict:
    audio_dir = run_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    out: dict[int, dict] = {}
    for sc in script["scenes"]:
        sid = sc["scene_id"]
        path = audio_dir / f"scene_{sid:02d}.wav"
        if path.exists() and path.stat().st_size > 100:
            import wave
            with wave.open(str(path)) as w:
                actual = w.getnframes() / w.getframerate()
        else:
            actual = synth_one(sc["narration"], path)
        sc["actual_audio_sec"] = actual
        out[sid] = {"audio_path": path, "actual_sec": actual}
    return out
