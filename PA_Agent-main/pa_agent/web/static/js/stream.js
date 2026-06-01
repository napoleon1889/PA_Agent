const API_BASE = "";

export function createStream(onFrame) {
    const es = new EventSource(`${API_BASE}/api/stream`);
    es.addEventListener("kline_frame", (e) => {
        const frame = JSON.parse(e.data);
        onFrame(frame);
    });
    es.onerror = () => console.warn("SSE error, reconnecting...");
    return () => es.close();
}
