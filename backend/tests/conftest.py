import os
import tempfile

# Set before the app is imported, so tests never touch real generated media.
os.environ["MEDIA_DIR"] = tempfile.mkdtemp(prefix="ai-short-video-tests-")
