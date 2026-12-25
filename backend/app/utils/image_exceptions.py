"""Errors raised while an uploaded image is checked and re-encoded."""


class InvalidImageError(Exception):
    """The file is not a readable JPEG, PNG or WebP image."""


class ImageTooLargeError(Exception):
    """The image has too many pixels."""
