"""
ctypes bindings for Canon EDSDK 64-bit Windows (EDSDK.dll).

DLLs must be present in: src/photobooth/services/backends/edsdk/
"""
import ctypes
import os
from pathlib import Path

_DLL_DIR = Path(__file__).parent / "edsdk"
os.add_dll_directory(str(_DLL_DIR))
_dll = ctypes.WinDLL(str(_DLL_DIR / "EDSDK.dll"))

# ---- Basic types (Windows MSVC: long = 32-bit) ----
EdsError  = ctypes.c_uint32
EdsUInt32 = ctypes.c_uint32
EdsInt32  = ctypes.c_int32
EdsBool   = ctypes.c_int32
EdsUInt64 = ctypes.c_uint64

# Opaque pointer (struct __EdsObject*)
EdsBaseRef = ctypes.c_void_p

EDS_MAX_NAME = 256

# ---- Property IDs ----
kEdsPropID_SaveTo           = 0x0000000B
kEdsPropID_Evf_OutputDevice = 0x00000500
kEdsPropID_Evf_Mode         = 0x00000501

# EVF output device flags
kEdsEvfOutputDevice_TFT = 1
kEdsEvfOutputDevice_PC  = 2

# SaveTo destinations
kEdsSaveTo_Camera = 1
kEdsSaveTo_Host   = 2
kEdsSaveTo_Both   = 3

# ---- Camera commands ----
kEdsCameraCommand_TakePicture                    = 0x00000000
kEdsCameraCommand_ExtendShutDownTimer            = 0x00000001
kEdsCameraCommand_PressShutterButton             = 0x00000004

kEdsCameraCommand_ShutterButton_OFF                  = 0x00000000
kEdsCameraCommand_ShutterButton_Halfway              = 0x00000001
kEdsCameraCommand_ShutterButton_Completely           = 0x00000003
kEdsCameraCommand_ShutterButton_Halfway_NonAF        = 0x00010001
kEdsCameraCommand_ShutterButton_Completely_NonAF     = 0x00010003

# ---- Object events ----
kEdsObjectEvent_All                    = 0x00000200
kEdsObjectEvent_DirItemRequestTransfer = 0x00000206

# ---- State events ----
kEdsStateEvent_All          = 0x00000100
kEdsStateEvent_Shutdown     = 0x00000101
kEdsStateEvent_CaptureError = 0x00000105

# ---- Property events ----
kEdsPropertyEvent_All             = 0x00000100
kEdsPropertyEvent_PropertyChanged = 0x00000101

# ---- File creation / access ----
kEdsFileCreateDisposition_CreateAlways = 1
kEdsAccess_ReadWrite                   = 2

# ---- Error codes ----
EDS_ERR_OK              = 0x00000000
EDS_ERR_OBJECT_NOTREADY = 0x00000081
EDS_ERR_DEVICE_BUSY     = 0x00000882


# ---- Structs ----

class EdsDeviceInfo(ctypes.Structure):
    _fields_ = [
        ("szPortName",          ctypes.c_char * EDS_MAX_NAME),
        ("szDeviceDescription", ctypes.c_char * EDS_MAX_NAME),
        ("deviceSubType",       EdsUInt32),
        ("reserved",            EdsUInt32),
    ]


class EdsDirectoryItemInfo(ctypes.Structure):
    _fields_ = [
        ("size",       EdsUInt64),
        ("isFolder",   EdsBool),
        ("groupID",    EdsUInt32),
        ("option",     EdsUInt32),
        ("szFileName", ctypes.c_char * EDS_MAX_NAME),
        ("format",     EdsUInt32),
        ("dateTime",   EdsUInt32),
    ]


class EdsCapacity(ctypes.Structure):
    _fields_ = [
        ("numberOfFreeClusters", EdsInt32),
        ("bytesPerSector",       EdsInt32),
        ("reset",                EdsBool),
    ]


# ---- Callback function types (EDSCALLBACK = __stdcall on Windows) ----
EdsObjectEventHandler   = ctypes.WINFUNCTYPE(EdsError, EdsUInt32, EdsBaseRef, ctypes.c_void_p)
EdsStateEventHandler    = ctypes.WINFUNCTYPE(EdsError, EdsUInt32, EdsUInt32,  ctypes.c_void_p)
EdsPropertyEventHandler = ctypes.WINFUNCTYPE(EdsError, EdsUInt32, EdsUInt32, EdsUInt32, ctypes.c_void_p)


# ---- Function bindings ----

def _fn(name: str, argtypes: list, restype=EdsError):
    f = getattr(_dll, name)
    f.argtypes = argtypes
    f.restype  = restype
    return f


EdsInitializeSDK  = _fn("EdsInitializeSDK", [])
EdsTerminateSDK   = _fn("EdsTerminateSDK",  [])
EdsRetain         = _fn("EdsRetain",         [EdsBaseRef], restype=EdsUInt32)
EdsRelease        = _fn("EdsRelease",        [EdsBaseRef], restype=EdsUInt32)

EdsGetCameraList   = _fn("EdsGetCameraList",   [ctypes.POINTER(EdsBaseRef)])
EdsGetChildCount   = _fn("EdsGetChildCount",   [EdsBaseRef, ctypes.POINTER(EdsUInt32)])
EdsGetChildAtIndex = _fn("EdsGetChildAtIndex", [EdsBaseRef, EdsInt32,  ctypes.POINTER(EdsBaseRef)])
EdsGetDeviceInfo   = _fn("EdsGetDeviceInfo",   [EdsBaseRef, ctypes.POINTER(EdsDeviceInfo)])

EdsOpenSession  = _fn("EdsOpenSession",  [EdsBaseRef])
EdsCloseSession = _fn("EdsCloseSession", [EdsBaseRef])

EdsGetPropertyData = _fn("EdsGetPropertyData", [EdsBaseRef, EdsUInt32, EdsInt32, EdsUInt32, ctypes.c_void_p])
EdsSetPropertyData = _fn("EdsSetPropertyData", [EdsBaseRef, EdsUInt32, EdsInt32, EdsUInt32, ctypes.c_void_p])

EdsSendCommand = _fn("EdsSendCommand", [EdsBaseRef, EdsUInt32, EdsInt32])
EdsSetCapacity = _fn("EdsSetCapacity", [EdsBaseRef, EdsCapacity])
EdsGetEvent    = _fn("EdsGetEvent",    [])

# Stream / EVF
EdsCreateMemoryStream = _fn("EdsCreateMemoryStream", [EdsUInt64, ctypes.POINTER(EdsBaseRef)])
EdsCreateEvfImageRef  = _fn("EdsCreateEvfImageRef",  [EdsBaseRef, ctypes.POINTER(EdsBaseRef)])
EdsDownloadEvfImage   = _fn("EdsDownloadEvfImage",   [EdsBaseRef, EdsBaseRef])
EdsGetPointer         = _fn("EdsGetPointer",         [EdsBaseRef, ctypes.POINTER(ctypes.c_void_p)])
EdsGetLength          = _fn("EdsGetLength",          [EdsBaseRef, ctypes.POINTER(EdsUInt64)])

# File download
EdsGetDirectoryItemInfo = _fn("EdsGetDirectoryItemInfo", [EdsBaseRef, ctypes.POINTER(EdsDirectoryItemInfo)])
EdsCreateFileStreamEx   = _fn("EdsCreateFileStreamEx",   [ctypes.c_wchar_p, EdsUInt32, EdsUInt32, ctypes.POINTER(EdsBaseRef)])
EdsDownload             = _fn("EdsDownload",             [EdsBaseRef, EdsUInt64, EdsBaseRef])
EdsDownloadComplete     = _fn("EdsDownloadComplete",     [EdsBaseRef])
EdsDownloadCancel       = _fn("EdsDownloadCancel",       [EdsBaseRef])

# Event handlers
EdsSetObjectEventHandler      = _fn("EdsSetObjectEventHandler",      [EdsBaseRef, EdsUInt32, EdsObjectEventHandler,   ctypes.c_void_p])
EdsSetCameraStateEventHandler = _fn("EdsSetCameraStateEventHandler", [EdsBaseRef, EdsUInt32, EdsStateEventHandler,    ctypes.c_void_p])
EdsSetPropertyEventHandler    = _fn("EdsSetPropertyEventHandler",    [EdsBaseRef, EdsUInt32, EdsPropertyEventHandler, ctypes.c_void_p])


def check(err: int, op: str = ""):
    """Raise RuntimeError if EDSDK returned a non-OK error code."""
    if err != EDS_ERR_OK:
        raise RuntimeError(f"EDSDK error 0x{err:08X} in {op!r}")
