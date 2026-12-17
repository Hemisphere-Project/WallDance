"""
Model management for WallDance.
Handles YOLO model loading, downloading, and TensorRT export.
"""

import os
import shutil
import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable, NamedTuple, Optional, Tuple, Union

import cv2
try:
    from ultralytics import YOLO
except ImportError as _no_ultralytics:   # A1: the CPU-only suite imports this module without the GPU stack;
    _NO_ULTRALYTICS = str(_no_ultralytics)  # a load there still fails, and says why

    def YOLO(*_args, **_kwargs):
        raise ImportError(f"ultralytics is not installed ({_NO_ULTRALYTICS}): no model can load")

from core.config import CV2_NUM_THREADS, MODELS_DIR
from core.engine_build import DYN_TAG, dyn_engine_name, dyn_sidecar_name, read_sidecar
from core.input_shape import STRIDE, engine_suffix, parse_shape


def _is_shape_suffix(text: str) -> bool:
    if text == DYN_TAG:
        return True
    try:
        return parse_shape(text) is not None
    except ValueError:
        return False


def _strip_size_suffix(model_name: str) -> str:
    """``yolo11l-pose.pt`` / ``yolo11l-pose_1536.engine`` / ``yolo11l-pose_1760x960`` / ``yolo11l-pose_dyn``
    -> ``yolo11l-pose``."""
    base_name = str(model_name).replace('.pt', '').replace('.engine', '')
    if '_' in base_name and (base_name.split('_')[-1].isdigit()
                             or _is_shape_suffix(base_name.split('_')[-1])):
        base_name = '_'.join(base_name.split('_')[:-1])
    return base_name


# PERF-1: `import ultralytics` runs cv2.setNumThreads(0) process-wide; undo it
# here too in case this module is the first importer (see core/pipeline.py).
cv2.setNumThreads(CV2_NUM_THREADS)

# Check if TensorRT is available
_TENSORRT_AVAILABLE = False
_TENSORRT_VERSION: Optional[str] = None   # an engine runs only on the TensorRT version that built it
try:
    import tensorrt
    _TENSORRT_AVAILABLE = True
    _TENSORRT_VERSION = str(getattr(tensorrt, "__version__", "")) or None
except ImportError:
    pass


# ---------------------------------------------------------------------------
# #t-070 E3: which engine runs a network input -- the one function the fitted input (core/fit_input.py), the load
# path, readiness and the swipe's engine checks share.
# ---------------------------------------------------------------------------
class EngineChoice(NamedTuple):
    """The engine that runs an input: ``path`` (None: none here), ``kind`` "static" | "dynamic" | None (no engine)
    | "failed" (no engine: the dynamic engine that would run it failed to load in this process), and ``reason``,
    one plain sentence naming the engine or, when there is none, what is missing."""
    path: Optional[str]
    kind: Optional[str]
    reason: str


FAILED = "failed"     # EngineChoice.kind: the dynamic engine that runs this input failed to load in this process


def _engine_dirs(models_dir: str) -> list:
    """Where engines are looked for, in order: ``WD_ENGINE_DIR`` (per-box engines, relative to the models folder's
    parent, as ``ModelManager.get_engine_path`` and tests/replay.py read it), then the models folder."""
    dirs = []
    override = os.environ.get("WD_ENGINE_DIR")
    if override:
        dirs.append(os.path.normpath(override if os.path.isabs(override) else os.path.join(
            os.path.dirname(os.path.abspath(models_dir)), override)))
    dirs.append(models_dir)
    return dirs


def _find_engine(name: str, models_dir: str) -> Optional[str]:
    for d in _engine_dirs(models_dir):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return None


def _input_wh(shape) -> Tuple[int, int]:
    """engine_for's ``shape`` -> (width, height): an int is a square, else (width, height)."""
    if isinstance(shape, bool):
        raise ValueError(f"{shape!r} is not a network input")
    if isinstance(shape, int):
        return int(shape), int(shape)
    w, h = (int(v) for v in shape)
    return w, h


def _input_label(w: int, h: int) -> str:
    """How the app writes an input: ``1536`` for a square, ``<height>x<width>`` for a rectangle (yolo_shape and
    the engine file names)."""
    return str(w) if w == h else f"{h}x{w}"


# a dynamic engine that failed to load in this process: (path, mtime) -> why; a rebuilt file (new mtime) is tried again
_FAILED_ENGINES: dict = {}


def note_engine_failure(path: str, why: str) -> None:
    """The load path: this engine file failed to load or to run its test inference."""
    try:
        _FAILED_ENGINES[(os.path.abspath(path), os.path.getmtime(path))] = why
    except OSError:
        pass


def _release_cuda_cache() -> None:
    """After a failed engine was let go: the blocks PyTorch's caching allocator kept from it (its bindings) go back
    to the driver before the next engine is built (as ``core.swipe_runner`` does at a swipe's end).  A no-op
    while CUDA is not initialised; never raises."""
    try:
        import torch
        torch.cuda.empty_cache()
    except Exception:  # noqa: BLE001
        pass


def forget_engine_failure(path: str) -> bool:
    """The banner's « Rebuild TRT » on a dynamic engine that failed: it is tried again at the next load (nothing
    deleted, nothing built).  True when a failure was recorded."""
    key = os.path.abspath(path)
    gone = [k for k in _FAILED_ENGINES if k[0] == key]
    for k in gone:
        del _FAILED_ENGINES[k]
    return bool(gone)


def _engine_failure(path: str) -> Optional[str]:
    try:
        return _FAILED_ENGINES.get((os.path.abspath(path), os.path.getmtime(path)))
    except OSError:
        return None


def engine_for(model: str, shape: Union[Tuple[int, int], int], *, models_dir: Optional[str] = None) -> EngineChoice:
    """The engine that runs ``model`` at the network input ``shape`` on this machine.

    ``shape`` = (width, height) of the network input, or an int for a square. (The engine files and the project's
    ``yolo_shape`` write a rectangle height x width: (width 992, height 1792) is ``<model>_1792x992.engine``.)

    The rule: the exact static engine first -- ``<model>_<n>.engine`` for a square, ``<model>_<h>x<w>.engine`` for a
    rectangle -- so every stored project and every pinned gate runs exactly as before; else the model's dynamic
    engine ``<model>_dyn.engine`` if the input lies inside its profile (read from its sidecar ``<model>_dyn.json``,
    built with this machine's TensorRT) and both sides are multiples of 32; else no engine (path and kind None) and
    the reason says what to build. ``WD_ENGINE_DIR`` is searched before the models folder (default
    ``core.config.MODELS_DIR``). Reads two small files at most; no TensorRT call.
    """
    base = _strip_size_suffix(os.path.basename(str(model)))
    models_dir = models_dir or MODELS_DIR
    try:
        w, h = _input_wh(shape)
    except (TypeError, ValueError):
        return EngineChoice(None, None, f"no engine for {base} @ {shape!r}: not a network input")
    label = f"{base} @ {_input_label(w, h)}"
    if w <= 0 or h <= 0 or w % STRIDE or h % STRIDE:
        return EngineChoice(None, None, f"no engine for {label}: each side must be a multiple of {STRIDE}")
    static_name = f"{base}_{_input_label(w, h)}.engine"
    path = _find_engine(static_name, models_dir)
    if path:
        return EngineChoice(path, "static", f"static engine {static_name}")
    build = "build the dynamic engine (about 5 min, at set-up only)"
    dyn_name = dyn_engine_name(base)
    path = _find_engine(dyn_name, models_dir)
    if not path:
        return EngineChoice(None, None, f"no engine for {label}: {build}")
    side = read_sidecar(os.path.join(os.path.dirname(path), dyn_sidecar_name(base)))
    if side is None:
        return EngineChoice(None, None, f"no engine for {label}: {dyn_name} has no readable "
                                        f"{dyn_sidecar_name(base)} - {build}")
    built_with = side.get("tensorrt")
    if _TENSORRT_VERSION and built_with and str(built_with) != _TENSORRT_VERSION:
        return EngineChoice(None, None, f"no engine for {label}: {dyn_name} was built with TensorRT {built_with}, "
                                        f"this machine runs {_TENSORRT_VERSION} - {build}")
    profile = side["profile"]
    if not profile.contains(h, w):
        return EngineChoice(None, None, f"no engine for {label}: outside the dynamic engine's profile "
                                        f"({profile.describe()})")
    failed = _engine_failure(path)
    if failed:
        # kind "failed": the dynamic engine would run it, but it failed to load in this process -- never offered
        # again until the file is rebuilt (the zone line and the toasts say « could not load », not « no engine »)
        return EngineChoice(None, FAILED, f"no engine for {label}: {dyn_name} failed to load ({failed})")
    return EngineChoice(path, "dynamic", f"dynamic engine {dyn_name} (profile {profile.describe()})")


class EngineLoadError(RuntimeError):
    """An exact load (``ModelManager.exact_input``: « Use it », a swipe Apply) could not run TensorRT at the input
    asked for; the loaded state is as it was before the load, and the model that ran keeps running."""


class ModelStatus(Enum):
    """Status of model preparation."""
    IDLE = "idle"
    CHECKING = "checking"
    DOWNLOADING = "downloading"
    EXPORTING_TENSORRT = "exporting_tensorrt"
    LOADING = "loading"
    READY = "ready"
    ERROR = "error"


@dataclass
class ModelProgress:
    """Progress information for model operations."""
    status: ModelStatus = ModelStatus.IDLE
    message: str = ""
    progress: float = 0.0  # 0.0 to 1.0
    error: Optional[str] = None


# One engine load at a time in the process (P5): ultralytics captures a CUDA graph when it loads a TensorRT
# engine, and CUDA work on another thread during that capture breaks it (and fails the other thread's call).
# The settings swipe's worker holds this lock for each candidate's run and stops when a live load begins.
ENGINE_LOAD_LOCK = threading.RLock()


def is_tensorrt_available() -> bool:
    """Check if TensorRT is available on this system."""
    return _TENSORRT_AVAILABLE


class ModelManager:
    """
    Manages YOLO model lifecycle:
    - Check if .pt model exists (download if missing via ultralytics)
    - Check if .engine exists (export if missing)
    - Load the appropriate model
    """

    # P1 defaults (also for instances built without __init__)
    shape: Optional[Tuple[int, int]] = None
    _loaded_shape: Optional[Tuple[int, int]] = None
    rect_fallback_reason: Optional[str] = None
    _loaded_engine: Optional[EngineChoice] = None
    exact_input: bool = False
    failed_engine: Optional[EngineChoice] = None

    def __init__(self, models_dir: str, use_tensorrt: bool = True, imgsz: int = 640):
        """
        Args:
            models_dir: Directory where models are stored
            use_tensorrt: If True, prefer TensorRT .engine files
            imgsz: Input image size for TensorRT engine (default 640)
        """
        self.models_dir = models_dir
        self.use_tensorrt = use_tensorrt
        self.imgsz = imgsz  # TensorRT engines are size-specific
        self.progress = ModelProgress()
        self._progress_callback: Optional[Callable[[ModelProgress], None]] = None
        self._using_tensorrt = False  # Track if we're using TensorRT engine
        self._tensorrt_fallback_reason: Optional[str] = None  # Why TensorRT wasn't used
        # P1: a rectangular input (height, width) the project asks for, the one
        # the loaded model runs (None = the square), and why they differ.
        self.shape: Optional[Tuple[int, int]] = None
        self._loaded_shape: Optional[Tuple[int, int]] = None
        self.rect_fallback_reason: Optional[str] = None
        # #t-070: the engine the loaded model runs (static or dynamic), None on PyTorch
        self._loaded_engine: Optional[EngineChoice] = None
        # #t-070 fitfix: the next load runs TensorRT at exactly the input asked for or fails, the loaded state as it
        # was (ModelController.request_setting's switch: « Use it », a swipe Apply) -- ``_load_exact``
        self.exact_input = False
        # the engine the last load tried and that failed (None: none failed): what the banner's rebuild acts on
        self.failed_engine: Optional[EngineChoice] = None

    def set_imgsz(self, imgsz: int):
        """Set the image size for TensorRT engines."""
        self.imgsz = imgsz

    def set_shape(self, shape: Optional[Tuple[int, int]]):
        """P1: ask for a rectangular input (height, width), or None for the square.
        Takes effect at the next load_model."""
        self.shape = (int(shape[0]), int(shape[1])) if shape else None

    def effective_shape(self) -> Optional[Tuple[int, int]]:
        """The rectangle the loaded model runs, or None (the square imgsz)."""
        return self._loaded_shape

    def set_progress_callback(self, callback: Callable[[ModelProgress], None]):
        """Set callback to receive progress updates."""
        self._progress_callback = callback

    def is_using_tensorrt(self) -> bool:
        """Check if currently loaded model is TensorRT engine."""
        return self._using_tensorrt
    
    def get_tensorrt_fallback_reason(self) -> Optional[str]:
        """Get reason why TensorRT wasn't used (None if TensorRT is being used)."""
        return self._tensorrt_fallback_reason

    def note_tensorrt_fallback(self, reason: str) -> None:
        """Record why the next load runs PyTorch although TensorRT is wanted (the
        operator declined an engine build): the banner / readiness row say it."""
        self._tensorrt_fallback_reason = reason

    def _update_progress(self, status: ModelStatus, message: str, progress: float = 0.0, error: Optional[str] = None):
        """Update progress and notify callback."""
        self.progress = ModelProgress(status=status, message=message, progress=progress, error=error)
        if self._progress_callback:
            self._progress_callback(self.progress)
        print(f"[ModelManager] {status.value}: {message} ({progress*100:.0f}%)")

    def get_pt_path(self, model_name: str) -> str:
        """Get path to .pt model file."""
        if not model_name.endswith('.pt'):
            model_name = f"{model_name}.pt"
        return os.path.join(self.models_dir, model_name)

    def static_engine_path(self, model_name: str, imgsz: Optional[int] = None,
                           shape: Optional[Tuple[int, int]] = None) -> str:
        """The static engine file of an input: ``<model>_<imgsz>.engine`` for the square, or for an explicit
        (height, width) ``<model>_<height>x<width>.engine`` -- what the in-app build writes and the banner's
        rebuild removes. ``WD_ENGINE_DIR`` wins when it holds the file."""
        base_name = _strip_size_suffix(model_name)
        sz = imgsz or self.imgsz
        name = f"{base_name}_{engine_suffix(sz, shape)}.engine"
        # Per-box engines (TRT engines only load on the TRT version that built
        # them): WD_ENGINE_DIR, relative to the repo root (e.g. models/dev37),
        # wins when it holds this engine; same override as tests/replay.py.
        return _find_engine(name, self.models_dir) or os.path.join(self.models_dir, name)

    def engine_choice(self, model_name: str, imgsz: Optional[int] = None, shape="auto") -> EngineChoice:
        """#t-070: the engine an input runs on (``engine_for``). ``shape`` "auto" (default): the rectangle
        ``self.shape`` when an engine runs it, else the square -- the load's own order; an explicit (height, width)
        that rectangle only; None the square only."""
        base_name = _strip_size_suffix(model_name)
        if shape == "auto":
            if self.shape:
                rect = self.engine_choice(base_name, imgsz, self.shape)
                if rect.path:
                    return rect
            shape = None
        sz = int(imgsz or self.imgsz)
        want = (int(shape[1]), int(shape[0])) if shape else sz
        return engine_for(base_name, want, models_dir=self.models_dir)

    def get_engine_path(self, model_name: str, imgsz: Optional[int] = None,
                        shape="auto") -> str:
        """Get path to .engine TensorRT file.

        Args:
            model_name: Model name
            imgsz: Image size (uses self.imgsz if not specified)
            shape: P1 -- "auto" (default): the rectangle ``self.shape`` when its
                engine exists, else the square; an explicit (height, width)
                names that rectangle's engine; None names the square's.
                Rectangles are named ``<model>_<height>x<width>.engine``.

        #t-070: "auto" names a STATIC engine file, as before -- the one the
        in-app build writes and the banner's rebuild removes, never the dynamic
        engine (a build of its own).  An explicit shape (or None) names the
        engine that RUNS that input (``engine_for``: its static engine, else the
        dynamic engine when its profile holds the input), else its static file:
        the swipe's candidates and its Apply count the dynamic engine.  Which
        engine a load takes: ``engine_choice``; whether one runs: ``engine_exists``.
        """
        if shape == "auto":
            if self.shape:
                rect = self.static_engine_path(model_name, imgsz, self.shape)
                if os.path.exists(rect):
                    return rect
            return self.static_engine_path(model_name, imgsz, None)
        choice = self.engine_choice(model_name, imgsz, shape)
        return choice.path or self.static_engine_path(model_name, imgsz, shape)

    def loaded_engine(self) -> Optional[EngineChoice]:
        """The engine the loaded model runs (None: PyTorch, or nothing loaded)."""
        return self._loaded_engine if self._using_tensorrt else None

    def engine_label(self, model_name: str) -> str:
        """For readiness: the engine file that runs -- or would run, or is missing -- with ``(dynamic, <input>)``
        when it is the dynamic engine (``yolo11l-pose_dyn.engine (dynamic, 1792x992)``)."""
        loaded = self.loaded_engine()
        if loaded is not None and loaded.path:
            path, kind = loaded.path, loaded.kind
            shape = self._loaded_shape
        else:
            choice = self.engine_choice(model_name)
            path, kind = choice.path or self.get_engine_path(model_name), choice.kind
            # "auto" tries the rectangle first: it is the rectangle's engine when one runs the rectangle
            rect_runs = bool(self.shape) and self.engine_choice(model_name, shape=self.shape).path is not None
            shape = self.shape if rect_runs else None
        name = os.path.basename(path)
        if kind == "dynamic":
            name += f" (dynamic, {engine_suffix(self.imgsz, shape)})"
        return name

    def model_exists(self, model_name: str) -> bool:
        """Check if .pt model exists."""
        return os.path.exists(self.get_pt_path(model_name))

    def engine_exists(self, model_name: str, imgsz: Optional[int] = None) -> bool:
        """Check if an engine runs the current input (#t-070: the project's rectangle,
        else the square; a static engine or the dynamic one -- ``engine_choice``)."""
        return self.engine_choice(model_name, imgsz).path is not None

    def load_model(self, model_name: str, force_pt: bool = False) -> YOLO:
        """Load a YOLO model (``_load_model``), one engine load at a time in the process (ENGINE_LOAD_LOCK)."""
        with ENGINE_LOAD_LOCK:
            return self._load_model(model_name, force_pt=force_pt)

    def _load_model(self, model_name: str, force_pt: bool = False) -> YOLO:
        """
        Load a YOLO model, with TensorRT export if needed.
        
        Args:
            model_name: Model name (e.g., "yolo11m-pose" or "yolo11m-pose.pt")
            force_pt: If True, skip TensorRT and use .pt directly
            
        Returns:
            Loaded YOLO model
            
        Raises:
            Exception if loading fails
        """
        os.makedirs(self.models_dir, exist_ok=True)
        
        # Normalize model name
        base_name = model_name.replace('.pt', '').replace('.engine', '')
        if getattr(self, "exact_input", False):
            return self._load_exact(base_name, force_pt=force_pt)
        pt_path = self.get_pt_path(base_name)
        self.failed_engine = None
        # P1 / #t-070 E3: a rectangle runs only on an engine that runs it -- its
        # own static engine, else the model's dynamic engine (engine_for); without
        # one, the square runs and readiness says why (no automatic export of a
        # rectangle).  The square: its static engine, else the dynamic engine,
        # else the in-app build below exports the static square.
        self._loaded_shape = None
        self.rect_fallback_reason = None
        self._loaded_engine = None
        rect_choice = None
        if self.shape:
            rect_choice = self.engine_choice(base_name, shape=self.shape)
            if rect_choice.path is None:
                self.rect_fallback_reason = rect_choice.reason
                print(f"[ModelManager] {rect_choice.reason} - the square {self.imgsz} runs "
                      "(extra/build_engines --dynamic builds the dynamic engine)")
                rect_choice = None
        choice = rect_choice or self.engine_choice(base_name, shape=None)
        engine_path = choice.path or self.static_engine_path(base_name)

        # Step 1: Check/download .pt model
        self._update_progress(ModelStatus.CHECKING, f"Checking {base_name}.pt...", 0.1)
        
        if not os.path.exists(pt_path):
            self._update_progress(ModelStatus.DOWNLOADING, f"Downloading {base_name}.pt...", 0.2)
            try:
                # YOLO will auto-download if model doesn't exist
                model = YOLO(f"{base_name}.pt")
                # Move to our models directory if downloaded elsewhere
                # (Ultralytics usually downloads to current dir or ~/.cache)
                self._update_progress(ModelStatus.DOWNLOADING, f"Downloaded {base_name}.pt", 0.4)
            except Exception as e:
                self._update_progress(ModelStatus.ERROR, f"Failed to download {base_name}.pt", 0.0, str(e))
                raise

        # Step 2: Check/export TensorRT engine
        use_engine = False
        if self.use_tensorrt and not force_pt and is_tensorrt_available():
            if os.path.exists(engine_path):
                # Engine already exists for current imgsz
                use_engine = True
            else:
                # Need to export with current imgsz
                self._update_progress(
                    ModelStatus.EXPORTING_TENSORRT,
                    f"Exporting TensorRT engine for {self.imgsz}x{self.imgsz} (this may take 2-5 minutes)...",
                    0.5
                )
                try:
                    # Load .pt model first
                    pt_model = YOLO(pt_path)
                    
                    # Export to TensorRT with FP16 and current imgsz
                    # This blocks and takes 2-5 minutes
                    self._update_progress(
                        ModelStatus.EXPORTING_TENSORRT,
                        f"Building TensorRT engine for {base_name} @ {self.imgsz}x{self.imgsz}...",
                        0.6
                    )
                    
                    # Export - this is the slow part
                    # Use the current imgsz setting
                    export_path = pt_model.export(
                        format="engine",
                        imgsz=self.imgsz,  # Use current imgsz setting
                        half=True,  # FP16 for speed
                        device=0,
                        verbose=False,
                    )
                    
                    # Move/rename to models dir with imgsz suffix
                    if export_path and os.path.exists(export_path):
                        # Rename to include imgsz (e.g., yolo11n-pose_960.engine)
                        target = engine_path  # Already includes imgsz from get_engine_path()
                        if os.path.abspath(export_path) != os.path.abspath(target):
                            shutil.move(export_path, target)
                        engine_path = target
                        use_engine = True
                    
                    self._update_progress(
                        ModelStatus.EXPORTING_TENSORRT,
                        f"TensorRT engine created: {os.path.basename(engine_path)}",
                        0.9
                    )
                    
                except Exception as e:
                    self._update_progress(
                        ModelStatus.LOADING,
                        f"TensorRT export failed, using PyTorch",
                        0.5,
                    )
                    print(f"TensorRT export failed: {e}")
                    print("Falling back to PyTorch model...")
                    self._tensorrt_fallback_reason = f"TensorRT export failed: {str(e)[:50]}"
                    use_engine = False
        elif self.use_tensorrt and not force_pt and not is_tensorrt_available():
            print("TensorRT not available on this system, using PyTorch model")
            self._update_progress(
                ModelStatus.LOADING,
                "TensorRT not available, using PyTorch",
                0.5
            )
            self._tensorrt_fallback_reason = "TensorRT not installed on this system"

        # Step 3: Load the model
        if use_engine and os.path.exists(engine_path):
            dynamic = choice.kind == "dynamic" and os.path.abspath(engine_path) == os.path.abspath(choice.path)
            self._update_progress(ModelStatus.LOADING, f"Loading TensorRT engine...", 0.95)
            if dynamic:
                print(f"[ModelManager] {base_name} @ {engine_suffix(self.imgsz, self.shape if rect_choice else None)}"
                      f" runs on the {choice.reason}")
            try:
                model = YOLO(engine_path)
                # Validate the engine with a test inference — incompatible engines
                # (wrong TRT version) load without error but fail at inference time.
                import numpy as np
                if dynamic:
                    # the input it will run, inside its profile (a 64 x 64 image letterboxes
                    # to the predictor's default 640 square, which a profile need not hold)
                    th, tw = self.shape if rect_choice else (self.imgsz, self.imgsz)
                    dummy = np.zeros((int(th), int(tw), 3), dtype=np.uint8)
                    _ = model(dummy, imgsz=(int(th), int(tw)), verbose=False)
                else:
                    dummy = np.zeros((64, 64, 3), dtype=np.uint8)
                    _ = model(dummy, verbose=False)
                self._using_tensorrt = True  # Track that we're using TensorRT
                self._tensorrt_fallback_reason = None  # Clear - TensorRT worked
                if rect_choice is not None:
                    self._loaded_shape = self.shape
                self._loaded_engine = (choice if os.path.abspath(engine_path) == os.path.abspath(choice.path or "")
                                       else EngineChoice(engine_path, "static",
                                                         f"static engine {os.path.basename(engine_path)}"))
                self._update_progress(ModelStatus.READY, f"TensorRT model ready: {base_name}", 1.0)
                return model
            except Exception as e:  # noqa: BLE001 - the words only: the traceback holds the half-loaded engine
                print(f"Failed to load TensorRT engine: {e}")
                words = str(e)[:60]
                why = f"{type(e).__name__}: {words}"
            # #t-070 loadfix: out of the except before anything else loads.  Inside it, the exception, its
            # traceback and the failed call's frames held the half-loaded engine (~0.5 GB of GPU) while the static
            # fallback was built beside it -- beside TouchDesigner that one could then fail too: PyTorch
            model = None
            _release_cuda_cache()
            if dynamic:
                # #t-070 fitfix: a dynamic engine that fails never ends on PyTorch while a static engine of
                # the project runs: it is skipped from now on, and the project's square static engine loads
                note_engine_failure(engine_path, why)
                self.failed_engine = choice
                self._tensorrt_fallback_reason = (f"TensorRT engine {os.path.basename(engine_path)} "
                                                  f"incompatible or failed: {words}")
                model = self._load_static_fallback(base_name, os.path.basename(engine_path), why)
                if model is not None:
                    return model
            else:
                self.failed_engine = EngineChoice(engine_path, "static",
                                                  f"static engine {os.path.basename(engine_path)}")
                self._tensorrt_fallback_reason = f"TensorRT engine incompatible or failed: {words}"
            print("Falling back to PyTorch model...")

        # Load .pt model (fallback or if TensorRT disabled/unavailable)
        self._update_progress(ModelStatus.LOADING, f"Loading PyTorch model...", 0.95)
        try:
            model = YOLO(pt_path)
            self._using_tensorrt = False  # Track that we're using PyTorch
            # PyTorch takes any input shape (multiples of 32): the rectangle runs
            self._loaded_shape = self.shape
            self.rect_fallback_reason = None
            self._update_progress(ModelStatus.READY, f"PyTorch model ready: {base_name}", 1.0)
            return model
        except Exception as e:
            self._update_progress(ModelStatus.ERROR, f"Failed to load model", 0.0, str(e))
            raise

    def _load_static_fallback(self, base_name: str, failed_name: str, why: str):
        """After the dynamic engine ``failed_name`` failed in a load: the project's square on its STATIC engine
        (TensorRT), or None when there is none (PyTorch then, loud: the red banner).  The project's input (its
        rectangle) stays what it asks for, as when its engine is missing; readiness says why the square runs."""
        fb = self.engine_choice(base_name, shape=None)
        if fb.kind != "static" or not fb.path:
            return None
        import numpy as np
        print(f"[ModelManager] {failed_name} failed ({why}): the static {os.path.basename(fb.path)} runs instead")
        try:
            model = YOLO(fb.path)
            _ = model(np.zeros((64, 64, 3), dtype=np.uint8), verbose=False)
        except Exception as e:  # noqa: BLE001 - PyTorch then, as before
            print(f"[ModelManager] the static {os.path.basename(fb.path)} failed too: {e}")
            return None
        self._using_tensorrt = True
        self._tensorrt_fallback_reason = None
        self._loaded_shape = None
        self._loaded_engine = fb
        self.rect_fallback_reason = (f"{failed_name} could not load ({why}): the static "
                                     f"{os.path.basename(fb.path)} runs") if self.shape else None
        self._update_progress(ModelStatus.READY, f"TensorRT model ready: {base_name}", 1.0)
        return model

    def _load_exact(self, base_name: str, force_pt: bool = False):
        """The exact load (``exact_input``, ModelController.request_setting's switch: « Use it », a swipe Apply):
        TensorRT at exactly the input asked for -- the rectangle ``self.shape``, else the square ``self.imgsz`` --
        on the engine ``engine_for`` names (its static engine, else the dynamic one), its first inference run at
        that input.  Anything else raises ``EngineLoadError`` and leaves the loaded state as it was: the model that
        runs keeps running (the caller keeps it).  Never a build, never the square for a rectangle, never PyTorch;
        a dynamic engine that fails is skipped from now on (``note_engine_failure``)."""
        want = f"{base_name} @ {engine_suffix(self.imgsz, self.shape)}"
        if force_pt or not self.use_tensorrt:
            raise EngineLoadError(f"{want}: TensorRT is off")
        if not is_tensorrt_available():
            raise EngineLoadError(f"{want}: TensorRT is not installed on this system")
        choice = self.engine_choice(base_name, shape=self.shape)
        if not choice.path or not os.path.exists(choice.path):
            raise EngineLoadError(choice.reason)
        th, tw = (int(v) for v in (self.shape or (self.imgsz, self.imgsz)))
        name = os.path.basename(choice.path)
        self._update_progress(ModelStatus.LOADING, f"Loading TensorRT engine {name}...", 0.95)
        import numpy as np
        model, err = None, None
        try:
            model = YOLO(choice.path)
            _ = model(np.zeros((th, tw, 3), dtype=np.uint8), imgsz=(th, tw), verbose=False)
        except Exception as e:  # noqa: BLE001 - the words only: the traceback would hold the half-loaded engine
            model, err = None, f"{type(e).__name__}: {str(e)[:60]}"
        if err is not None:
            _release_cuda_cache()                # what the failed engine's bindings left cached (+86 MiB on mgr-ran)
            if choice.kind == "dynamic":
                note_engine_failure(choice.path, err)
            self._update_progress(ModelStatus.ERROR, f"{name} could not load", 0.0, err)
            raise EngineLoadError(f"{name} could not load ({err})")
        self._using_tensorrt = True
        self._tensorrt_fallback_reason = None
        self.rect_fallback_reason = None
        self._loaded_shape = self.shape
        self._loaded_engine = choice
        self._update_progress(ModelStatus.READY, f"TensorRT model ready: {base_name} @ {want}", 1.0)
        return model

    def get_available_models(self) -> list:
        """Get list of available model base names in models directory."""
        models = set()
        if os.path.exists(self.models_dir):
            for f in os.listdir(self.models_dir):
                if f.endswith('.pt') or f.endswith('.engine'):
                    base = f.replace('.pt', '').replace('.engine', '')
                    if 'pose' in base:  # Only pose models
                        models.add(base)
        return sorted(models)

    def get_model_info(self, model_name: str) -> dict:
        """Get info about a model (what files exist, etc.)."""
        base_name = model_name.replace('.pt', '').replace('.engine', '')
        pt_path = self.get_pt_path(base_name)
        engine_path = self.get_engine_path(base_name)
        
        info = {
            'name': base_name,
            'pt_exists': os.path.exists(pt_path),
            'engine_exists': os.path.exists(engine_path),
            'pt_size_mb': 0,
            'engine_size_mb': 0,
        }
        
        if info['pt_exists']:
            info['pt_size_mb'] = os.path.getsize(pt_path) / (1024 * 1024)
        if info['engine_exists']:
            info['engine_size_mb'] = os.path.getsize(engine_path) / (1024 * 1024)
            
        return info
