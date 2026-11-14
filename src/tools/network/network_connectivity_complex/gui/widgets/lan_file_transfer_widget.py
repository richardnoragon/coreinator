"""Compatibility shim for legacy widget imports."""

from src.tools.network.network_connectivity_complex.tools.lan_file_transfer import LANFileTransfer


class LANFileTransferWidget(LANFileTransfer):
    """Backward-compatible alias used by older GUI imports."""

    pass


__all__ = ["LANFileTransferWidget"]
