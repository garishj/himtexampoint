// Session media — module-level singleton that keeps the webcam + mic stream
// AND an in-progress ChunkedRecorder alive across route changes, so the
// candidate grants camera/mic permission exactly ONCE (on the Environment
// Check page) and the recording runs continuously until they submit the test.
//
// Why module-level and not React Context? A MediaStream contains native
// resources (camera + mic tracks) that we do not want to tear down and
// re-acquire on every route transition. React re-renders and remounts would
// stop and restart the recorder. A plain module variable is the simplest,
// safest bridge between `EnvironmentCheck` and `LiveTest`.

import { ChunkedRecorder, pickMime, stopAllTracks, makeChunkUploader } from "./media";

let _camStream = null;
let _webcamRecorder = null;
let _recorderStarted = false;
let _webcamChunkUploader = null;

export function setSessionCamStream(stream) {
  _camStream = stream;
}

export function getSessionCamStream() {
  return _camStream;
}

export function getSessionWebcamChunkUploader() {
  return _webcamChunkUploader;
}

/**
 * Starts a webcam (video + audio) recorder on the already-granted session
 * stream AND a serial chunk-uploader that POSTs each MediaRecorder timeslice
 * to `/api/student/attempt/{attemptId}/recording-chunk` as it arrives.
 *
 * If `api` / `attemptId` are provided, every chunk is uploaded immediately —
 * so a browser crash or network drop loses at most the last in-flight chunk
 * instead of the entire session. Idempotent.
 */
export function startSessionWebcamRecording({ api, attemptId } = {}) {
  if (_recorderStarted && _webcamRecorder) return _webcamRecorder;
  if (!_camStream) return null;

  if (api && attemptId && !_webcamChunkUploader) {
    _webcamChunkUploader = makeChunkUploader({ api, attemptId, kind: "webcam" });
  }
  const onChunk = _webcamChunkUploader ? (blob) => _webcamChunkUploader.push(blob) : undefined;
  _webcamRecorder = new ChunkedRecorder(_camStream, pickMime(true), {
    onChunk,
    // ~250 kbps keeps a full 30-min session under 60 MB total and makes
    // each 5-second timeslice chunk ~150 KB — small enough to upload in
    // under a second on weak Wi-Fi even during an Object Storage outage
    // where writes are going to local disk fallback.
    videoBitsPerSecond: 250_000,
  });
  _webcamRecorder.start();
  _recorderStarted = true;
  return _webcamRecorder;
}

export function getSessionWebcamRecorder() {
  return _webcamRecorder;
}

export function hasSessionWebcamRecording() {
  return !!_recorderStarted;
}

/**
 * Stops the recorder and returns the final blob. Also releases the camera.
 * Call this once the student has fully submitted the test.
 */
export async function stopSessionWebcamRecording() {
  let blob = null;
  if (_webcamRecorder) {
    try { blob = await _webcamRecorder.stop(); } catch (e) { /* noop */ }
  }
  _webcamRecorder = null;
  _recorderStarted = false;
  return blob;
}

export function releaseSessionMedia() {
  stopAllTracks(_camStream);
  _camStream = null;
  _webcamRecorder = null;
  _recorderStarted = false;
  _webcamChunkUploader = null;
}
