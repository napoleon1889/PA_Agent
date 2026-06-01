const API_BASE = "";

export async function fetchSnapshot() {
    const res = await fetch(`${API_BASE}/api/data/snapshot`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
}
