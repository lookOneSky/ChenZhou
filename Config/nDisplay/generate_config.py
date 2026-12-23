"""Generate the four-surface UE 5.4 nDisplay configuration from settings.json."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys


SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_PATH = SCRIPT_DIR.parents[1] / "ChenZhou.uproject"
SCREEN_NAMES = ("front", "floor", "left", "right")
GEOMETRY_FIELDS = ("front_width", "front_height", "floor_height", "left_width", "right_width")
INT32_MAX = 2147483647


def require_object(value, field):
    if not isinstance(value, dict):
        raise ValueError(f"{field}: expected a JSON object")
    return value


def require_number(value, field, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field}: expected a finite number")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite or (positive and value <= 0):
        requirement = "a finite number greater than zero" if positive else "a finite number"
        raise ValueError(f"{field}: expected {requirement}")


def require_integer(value, field, minimum=-INT32_MAX - 1):
    if type(value) is not int or not minimum <= value <= INT32_MAX:
        raise ValueError(f"{field}: expected an integer from {minimum} to {INT32_MAX}")


def validate_vector(value, field, axes):
    require_object(value, field)
    for axis in axes:
        require_number(value.get(axis), f"{field}.{axis}")


def validate_settings(settings):
    """Reject invalid fields and overlapping viewports before changing any file."""
    require_object(settings, "settings")
    if not isinstance(settings.get("description"), str):
        raise ValueError("description: expected a string")
    if not isinstance(settings.get("engine_dir"), str):
        raise ValueError("engine_dir: expected a string (empty uses the UE 5.4 registry entry)")
    if type(settings.get("follow_player_camera")) is not bool:
        raise ValueError("follow_player_camera: expected true or false")
    if not isinstance(settings.get("host"), str) or not settings["host"].strip():
        raise ValueError("host: expected a nonempty hostname or IP address")
    validate_vector(settings.get("view_origin_cm"), "view_origin_cm", ("x", "y", "z"))
    window_origin = require_object(settings.get("window_origin_px"), "window_origin_px")
    for axis in ("x", "y"):
        require_integer(window_origin.get(axis), f"window_origin_px.{axis}")

    geometry = require_object(settings.get("geometry_cm"), "geometry_cm")
    for name in GEOMETRY_FIELDS:
        require_number(geometry.get(name), f"geometry_cm.{name}", positive=True)

    screens = require_object(settings.get("screens"), "screens")
    if set(screens) != set(SCREEN_NAMES):
        raise ValueError("screens: expected exactly front, floor, left and right")
    rectangles = []
    for name in SCREEN_NAMES:
        field = f"screens.{name}"
        screen = require_object(screens[name], field)
        rectangle = require_object(screen.get("output_rect_px"), f"{field}.output_rect_px")
        for key in ("x", "y", "width", "height"):
            require_integer(rectangle.get(key), f"{field}.output_rect_px.{key}", 0 if key in ("x", "y") else 1)
        right = rectangle["x"] + rectangle["width"]
        bottom = rectangle["y"] + rectangle["height"]
        if right > INT32_MAX or bottom > INT32_MAX:
            raise ValueError(f"{field}.output_rect_px: right and bottom edges must fit a signed 32-bit integer")
        for other_name, other in rectangles:
            overlap = (
                rectangle["x"] < other["x"] + other["width"]
                and right > other["x"]
                and rectangle["y"] < other["y"] + other["height"]
                and bottom > other["y"]
            )
            if overlap:
                raise ValueError(f"{field}.output_rect_px: overlaps screens.{other_name}.output_rect_px")
        rectangles.append((name, rectangle))


def build_config(settings):
    """Keep the room in floor coordinates while the root follows the viewer's eye."""
    eye = settings["view_origin_cm"]
    zero_rotation = {"pitch": 0, "yaw": 0, "roll": 0}
    geometry = settings["geometry_cm"]
    front_width = geometry["front_width"]
    front_height = geometry["front_height"]
    floor_height = geometry["floor_height"]
    front_x = floor_height / 2
    half_height = front_height / 2
    # Side front edges meet the front wall; floor width and wall heights stay aligned.
    surfaces = {
        "front": (front_width, front_height, front_x, 0, half_height, 0, 0),
        "floor": (front_width, floor_height, 0, 0, 0, -90, 0),
        "left": (geometry["left_width"], front_height, front_x - geometry["left_width"] / 2, -front_width / 2, half_height, 0, -90),
        "right": (geometry["right_width"], front_height, front_x - geometry["right_width"] / 2, front_width / 2, half_height, 0, 90),
    }
    screens = {}
    viewports = {}
    window_width = 0
    window_height = 0
    for name in SCREEN_NAMES:
        width, height, x, y, z, pitch, yaw = surfaces[name]
        screen_id = f"scr_{name}"
        screens[screen_id] = {
            "parentId": "room_origin",
            "location": {"x": x, "y": y, "z": z},
            "rotation": {"pitch": pitch, "yaw": yaw, "roll": 0},
            "size": {"width": width, "height": height},
        }
        rectangle = settings["screens"][name]["output_rect_px"]
        region = {"x": rectangle["x"], "y": rectangle["y"], "w": rectangle["width"], "h": rectangle["height"]}
        viewports[f"vp_{name}"] = {
            "camera": "DefaultViewPoint",
            "bufferRatio": 1,
            "gPUIndex": -1,
            "allowCrossGPUTransfer": False,
            "isShared": False,
            "region": region,
            "projectionPolicy": {"type": "simple", "parameters": {"screen": screen_id}},
        }
        window_width = max(window_width, region["x"] + region["w"])
        window_height = max(window_height, region["y"] + region["h"])

    return {"nDisplay": {
        "description": settings["description"],
        "version": "5.00",
        "assetPath": "",
        "misc": {
            "bFollowLocalPlayerCamera": settings["follow_player_camera"],
            "bExitOnEsc": True,
            "bOverrideViewportsFromExternalConfig": True,
            "bOverrideTransformsFromExternalConfig": True,
        },
        "scene": {
            "xforms": {"room_origin": {
                "parentId": "",
                "location": {axis: -eye[axis] for axis in ("x", "y", "z")},
                "rotation": zero_rotation,
            }},
            "cameras": {"DefaultViewPoint": {
                "parentId": "",
                "location": {"x": 0, "y": 0, "z": 0},
                "rotation": zero_rotation,
                "interpupillaryDistance": 6.4,
                "swapEyes": False,
                "stereoOffset": "none",
            }},
            "screens": screens,
        },
        "cluster": {
            "primaryNode": {"id": "node_0", "ports": {
                "ClusterSync": 41001, "ClusterEventsJson": 41003, "ClusterEventsBinary": 41004,
            }},
            "sync": {
                "renderSyncPolicy": {"type": "ethernet", "parameters": {}},
                "inputSyncPolicy": {"type": "ReplicatePrimary", "parameters": {}},
            },
            "nodes": {"node_0": {
                "host": settings["host"].strip(),
                "sound": True,
                "fullScreen": False,
                "window": {
                    "x": settings["window_origin_px"]["x"],
                    "y": settings["window_origin_px"]["y"],
                    "w": window_width,
                    "h": window_height,
                },
                "viewports": viewports,
            }},
        },
    }}


def find_engine(settings):
    """An explicit engine path wins; otherwise use the UE 5.4 installation entry."""
    engine_path = settings["engine_dir"].strip()
    if not engine_path:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\EpicGames\Unreal Engine\5.4") as key:
                engine_path = winreg.QueryValueEx(key, "InstalledDirectory")[0]
        except OSError as error:
            raise ValueError("engine_dir: UE 5.4 was not found in the registry; enter its installation path") from error
    engine = Path(engine_path).expanduser()
    if not engine.is_absolute():
        engine = SCRIPT_DIR / engine
    editor = engine.resolve() / "Engine" / "Binaries" / "Win64" / "UnrealEditor.exe"
    if not editor.is_file():
        raise ValueError(f"engine_dir: UnrealEditor.exe was not found at {editor}")
    return editor


def build_launch_command(editor, config, config_path):
    """Use the same engine, input and borderless overrides as UE 5.4 Switchboard."""
    window = config["nDisplay"]["cluster"]["nodes"]["node_0"]["window"]
    return [
        str(editor), str(PROJECT_PATH), "-game", "-dc_cluster", "-dc_dev_mono",
        f"-dc_cfg={config_path}", "-dc_node=node_0", "-nosplash", "-fixedseed",
        "-ini:Engine:[/Script/Engine.Engine]:GameEngine=/Script/DisplayCluster.DisplayClusterGameEngine,"
        "[/Script/Engine.Engine]:GameViewportClientClassName=/Script/DisplayCluster.DisplayClusterViewportClient,"
        "[/Script/Engine.UserInterfaceSettings]:bAllowHighDPIInGameMode=True",
        "-ini:Game:[/Script/EngineSettings.GeneralProjectSettings]:bUseBorderlessWindow=True",
        "-ini:Input:[/Script/Engine.InputSettings]:DefaultPlayerInputClass=/Script/DisplayCluster.DisplayClusterPlayerInput",
        "-windowed", "-forceres", f"WinX={window['x']}", f"WinY={window['y']}",
        f"ResX={window['w']}", f"ResY={window['h']}",
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launch", action="store_true", help="generate the configuration and launch the game")
    arguments = parser.parse_args()
    try:
        settings_path = SCRIPT_DIR / "settings.json"
        settings = json.loads(settings_path.read_text(encoding="utf-8-sig"))
        validate_settings(settings)
        config = build_config(settings)
        config_path = SCRIPT_DIR / "FourSurface.ndisplay"
        command = None
        if arguments.launch:
            if not PROJECT_PATH.is_file():
                raise ValueError(f"project: file does not exist: {PROJECT_PATH}")
            command = build_launch_command(find_engine(settings), config, config_path)
        content = json.dumps(config, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        config_path.write_text(content, encoding="utf-8")
        print(f"Generated: {config_path}")
        if command:
            subprocess.Popen(command, cwd=PROJECT_PATH.parent)
            print("Started the four-surface nDisplay game. Press Escape in the game to exit.")
        return 0
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
