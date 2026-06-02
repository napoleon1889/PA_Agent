const API_BASE = "";

export async function fetchSnapshot() {
    const res = await fetch(`${API_BASE}/api/data/snapshot`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
}

export async function submitAnalysis(barCount = 80, stance = "balanced") {
    const res = await fetch(`${API_BASE}/api/analysis/submit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bar_count: barCount, stance: stance }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res;
}

export async function fetchSettings() {
    const res = await fetch(`${API_BASE}/api/settings`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
}

export async function saveSettings(payload) {
    const res = await fetch(`${API_BASE}/api/settings`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
}

export async function fetchLedger() {
    const res = await fetch(`${API_BASE}/api/ledger`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
}
