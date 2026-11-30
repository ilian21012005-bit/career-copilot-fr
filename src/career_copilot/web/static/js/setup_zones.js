/** Zone editor component for Stage/Alternance and Job étudiant search perimeters. */

import { el } from "./dom.js";

let zoneRowSeq = 0;

export function createZoneEditor(title, initialZones, defaultKm) {
  const listNode = el("div", { className: "record-list" });
  const rows = [];

  const renderRows = () => {
    listNode.replaceChildren(
      ...rows.map((row, idx) => {
        const needsGps = row.lat.value === "" || row.lon.value === "";
        const gpsSummary = row.lat.value && row.lon.value
          ? `Coordonnées GPS (${row.lat.value}, ${row.lon.value})`
          : "Coordonnées GPS (à renseigner)";
        return el(
          "div",
          { className: "zone-row" },
          el(
            "div",
            { className: "zone-row-head" },
            el(
              "div",
              { className: "form-grid field-grow" },
              el("div", { className: "field field-grow" }, el("label", { for: row.ids.name, text: "Ville / Bassin" }), row.name),
              el("div", { className: "field field-sm" }, el("label", { for: row.ids.dept, text: "Dépt." }), row.dept),
              el("div", { className: "field field-sm" }, el("label", { for: row.ids.km, text: "Rayon (km)" }), row.km),
            ),
            el("button", {
              type: "button",
              className: "btn btn-danger btn-sm",
              text: "Retirer",
              on: { click: () => { rows.splice(idx, 1); renderRows(); } },
            }),
          ),
          el(
            "details",
            { className: "gps-details", ...(needsGps ? { open: true } : {}) },
            el("summary", { text: gpsSummary }),
            el(
              "div",
              { className: "form-grid" },
              el("div", { className: "field field-sm" }, el("label", { for: row.ids.lat, text: "Latitude" }), row.lat),
              el("div", { className: "field field-sm" }, el("label", { for: row.ids.lon, text: "Longitude" }), row.lon),
            ),
          ),
        );
      }),
    );
  };

  const addRow = (z = {}) => {
    const seq = ++zoneRowSeq;
    const ids = {
      name: `zone-name-${seq}`,
      dept: `zone-dept-${seq}`,
      km: `zone-km-${seq}`,
      lat: `zone-lat-${seq}`,
      lon: `zone-lon-${seq}`,
    };
    rows.push({
      ids,
      name: el("input", { id: ids.name, className: "input", type: "text", placeholder: "Ex : Ville cible", value: z.name || "" }),
      dept: el("input", { id: ids.dept, className: "input", type: "text", placeholder: "75", value: z.department || "" }),
      lat: el("input", { id: ids.lat, className: "input", type: "number", step: "any", min: "-90", max: "90", value: z.lat ?? "" }),
      lon: el("input", { id: ids.lon, className: "input", type: "number", step: "any", min: "-180", max: "180", value: z.lon ?? "" }),
      km: el("input", { id: ids.km, className: "input", type: "number", min: "1", max: "150", step: "1", value: z.km ?? defaultKm }),
      insee: z.insee || "",
      label: z.label || "",
    });
    renderRows();
  };

  (initialZones || []).forEach(addRow);

  const section = el(
    "div",
    { className: "section-block" },
    el(
      "div",
      { className: "section-head" },
      el("h3", { text: title }),
      el("button", { type: "button", className: "btn btn-secondary btn-sm", text: "+ Ajouter une zone", on: { click: () => addRow() } }),
    ),
    listNode,
  );

  const parseRow = (r) => {
    const name = String(r.name.value ?? "").trim();
    const latRaw = String(r.lat.value ?? "").trim();
    const lonRaw = String(r.lon.value ?? "").trim();
    const kmRaw = String(r.km.value ?? "").trim();
    if (!name || latRaw === "" || lonRaw === "" || kmRaw === "") return null;
    const lat = Number(latRaw);
    const lon = Number(lonRaw);
    const km = Number(kmRaw);
    if (!Number.isFinite(lat) || lat < -90 || lat > 90) return null;
    if (!Number.isFinite(lon) || lon < -180 || lon > 180) return null;
    if (!Number.isFinite(km) || km < 1 || km > 150) return null;
    const dept = r.dept.value.trim();
    return {
      name,
      department: dept,
      insee: r.insee,
      lat,
      lon,
      km,
      label: r.label || (dept ? `${name} (${dept})` : name),
    };
  };

  const readZonesDetailed = () => {
    const zones = [];
    let incompleteCount = 0;
    for (const r of rows) {
      const parsed = parseRow(r);
      if (parsed) zones.push(parsed);
      else incompleteCount += 1;
    }
    return { zones, incompleteCount };
  };

  const readZones = () => readZonesDetailed().zones;

  return { section, readZones, readZonesDetailed, addRow, hasRows: () => rows.length > 0 };
}
