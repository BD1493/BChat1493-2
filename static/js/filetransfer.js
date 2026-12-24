// filetransfer.js — peer-to-peer file transfer via WebRTC DataChannel.
// Nothing touches the server's database: files stream directly between the
// two browsers. The receiver picks a local folder (File System Access API)
// and must accept before any bytes move. Requires login (checked server-side
// via the socket handlers) and Chromium-based browsers for folder-write
// (Safari/Firefox fall back to a normal "Save As" download prompt).

window.BChatFileTransfer = (function () {
  "use strict";
  const ICE_SERVERS = [{ urls: "stun:stun.l.google.com:19302" }];
  let socket = null;
  let saveDirHandle = null;
  const pending = {}; // transfer_id -> { pc, channel, meta, chunks, receivedBytes }

  function init(socketInstance) {
    socket = socketInstance;
    socket.on("file_transfer_offer", handleIncomingOffer);
    socket.on("file_transfer_response", handleResponse);
    socket.on("file_transfer_signal", handleSignal);
  }

  async function chooseSaveFolder() {
    if (!window.showDirectoryPicker) {
      alert("Your browser doesn't support folder access — received files will use a normal download prompt instead.");
      return null;
    }
    saveDirHandle = await window.showDirectoryPicker({ mode: "readwrite" });
    return saveDirHandle;
  }

  function genId() { return "ft-" + Math.random().toString(36).slice(2) + Date.now(); }

  async function sendFile(targetUsername, file) {
    const transfer_id = genId();
    const pc = new RTCPeerConnection({ iceServers: ICE_SERVERS });
    const channel = pc.createDataChannel("file");
    pending[transfer_id] = { pc, channel, file, target: targetUsername, role: "sender" };

    pc.onicecandidate = (e) => { if (e.candidate) socket.emit("file_transfer_signal", { target: targetUsername, transfer_id, payload: { type: "ice", candidate: e.candidate } }); };
    channel.onopen = () => streamFile(transfer_id);

    socket.emit("file_transfer_offer", { target: targetUsername, file_name: file.name, file_size: file.size, transfer_id });

    // Wait for accept before creating the SDP offer (avoids wasting a connection if rejected).
    pending[transfer_id]._awaitAccept = new Promise((resolve) => { pending[transfer_id]._resolveAccept = resolve; });
    const accepted = await pending[transfer_id]._awaitAccept;
    if (!accepted) { pc.close(); delete pending[transfer_id]; return; }

    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    socket.emit("file_transfer_signal", { target: targetUsername, transfer_id, payload: { type: "offer", sdp: offer } });
  }

  function streamFile(transfer_id) {
    const entry = pending[transfer_id];
    const CHUNK_SIZE = 16 * 1024;
    const file = entry.file;
    let offset = 0;
    const reader = new FileReader();
    reader.onload = (e) => {
      entry.channel.send(e.target.result);
      offset += e.target.result.byteLength;
      if (offset < file.size) readSlice();
      else entry.channel.send(JSON.stringify({ __done: true }));
    };
    function readSlice() { reader.readAsArrayBuffer(file.slice(offset, offset + CHUNK_SIZE)); }
    readSlice();
  }

  function handleIncomingOffer(data) {
    const evt = new CustomEvent("bchat-file-offer", { detail: data });
    window.dispatchEvent(evt); // UI listens for this to show accept/reject prompt
    pending[data.transfer_id] = { role: "receiver", from: data.from, meta: data, chunks: [], receivedBytes: 0 };
  }

  async function respondToOffer(transfer_id, accept) {
    const entry = pending[transfer_id];
    if (!entry) return;
    socket.emit("file_transfer_response", { target: entry.from, transfer_id, accepted: accept });
    if (!accept) { delete pending[transfer_id]; return; }
    if (!saveDirHandle) await chooseSaveFolder();

    const pc = new RTCPeerConnection({ iceServers: ICE_SERVERS });
    entry.pc = pc;
    pc.onicecandidate = (e) => { if (e.candidate) socket.emit("file_transfer_signal", { target: entry.from, transfer_id, payload: { type: "ice", candidate: e.candidate } }); };
    pc.ondatachannel = (event) => {
      const channel = event.channel;
      entry.channel = channel;
      channel.onmessage = (msgEvent) => handleIncomingChunk(transfer_id, msgEvent.data);
    };
  }

  function handleResponse(data) {
    const entry = pending[data.transfer_id];
    if (entry && entry._resolveAccept) entry._resolveAccept(data.accepted);
    window.dispatchEvent(new CustomEvent("bchat-file-response", { detail: data }));
  }

  async function handleSignal(data) {
    const entry = pending[data.transfer_id];
    if (!entry || !entry.pc) return;
    const payload = data.payload;
    if (payload.type === "offer") {
      await entry.pc.setRemoteDescription(new RTCSessionDescription(payload.sdp));
      const answer = await entry.pc.createAnswer();
      await entry.pc.setLocalDescription(answer);
      socket.emit("file_transfer_signal", { target: entry.from, transfer_id: data.transfer_id, payload: { type: "answer", sdp: answer } });
    } else if (payload.type === "answer") {
      await entry.pc.setRemoteDescription(new RTCSessionDescription(payload.sdp));
    } else if (payload.type === "ice") {
      try { await entry.pc.addIceCandidate(new RTCIceCandidate(payload.candidate)); } catch (e) {}
    }
  }

  async function handleIncomingChunk(transfer_id, data) {
    const entry = pending[transfer_id];
    if (typeof data === "string") {
      try {
        const msg = JSON.parse(data);
        if (msg.__done) { await finalizeFile(transfer_id); return; }
      } catch (e) {}
      return;
    }
    entry.chunks.push(data);
    entry.receivedBytes += data.byteLength || data.size || 0;
    window.dispatchEvent(new CustomEvent("bchat-file-progress", { detail: { transfer_id, received: entry.receivedBytes, total: entry.meta.file_size } }));
  }

  async function finalizeFile(transfer_id) {
    const entry = pending[transfer_id];
    const blob = new Blob(entry.chunks);
    if (saveDirHandle) {
      try {
        const fileHandle = await saveDirHandle.getFileHandle(entry.meta.file_name, { create: true });
        const writable = await fileHandle.createWritable();
        await writable.write(blob);
        await writable.close();
      } catch (e) { downloadBlobFallback(blob, entry.meta.file_name); }
    } else {
      downloadBlobFallback(blob, entry.meta.file_name);
    }
    window.dispatchEvent(new CustomEvent("bchat-file-complete", { detail: { transfer_id, file_name: entry.meta.file_name } }));
    delete pending[transfer_id];
  }

  function downloadBlobFallback(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  return { init, chooseSaveFolder, sendFile, respondToOffer };
})();
