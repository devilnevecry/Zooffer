import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef, useState } from "react";
import { label, type Model, t } from "./client";
import { useApp } from "./ui";

export default function DistrictMap({
  items,
  select,
  attribution,
}: {
  items: Model<"LocalCard">[];
  select: (id: string) => void;
  attribution: string | null;
}) {
  const container = useRef<HTMLElement>(null);
  const [failed, setFailed] = useState(false);
  const { me, refData } = useApp();
  const city = refData.cities.find((c) => c.id === me.city);
  const latestSelect = useRef(select);
  useEffect(() => {
    latestSelect.current = select;
  }, [select]);
  useEffect(() => {
    if (!container.current || !city || failed) return;
    const map = L.map(container.current, {
      zoomAnimation: false,
      fadeAnimation: false,
      markerZoomAnimation: false,
      minZoom: 10,
      maxZoom: 14,
      maxBounds: [
        [city.lat - 0.2, city.lon - 0.28],
        [city.lat + 0.2, city.lon + 0.28],
      ],
      scrollWheelZoom: false,
      attributionControl: false,
      zoomControl: false,
    }).setView([city.lat, city.lon], 11);
    L.control
      .zoom({ zoomInTitle: t("Приблизить", "Zoom in"), zoomOutTitle: t("Отдалить", "Zoom out") })
      .addTo(map);
    L.tileLayer("/api/v1/map/tiles/{z}/{x}/{y}.png", { noWrap: true, keepBuffer: 1 })
      .on("tileerror", () => setFailed(true))
      .addTo(map);
    for (const area of refData.districts) {
      const count = items.filter((v) => v.district === area.id).length;
      if (!count) continue;
      const dot = document.createElement("span");
      dot.className = "area-dot";
      dot.textContent = String(count);
      const name = `${label(area)} · ${count}`;
      const marker = L.marker([area.lat, area.lon], {
        title: name,
        alt: name,
        icon: L.divIcon({ className: "district-pin", html: dot, iconSize: [44, 44] }),
      }).addTo(map);
      marker.getElement()?.setAttribute("aria-label", name);
      marker.on("click", () => latestSelect.current(area.id));
    }
    const resize = new ResizeObserver(() => map.invalidateSize({ pan: false }));
    resize.observe(container.current);
    return () => {
      resize.disconnect();
      map.remove();
    };
  }, [city, failed, items, refData.districts]);
  if (!city || failed)
    return (
      <p className="notice" role="status">
        {t(
          "Карта не загрузилась. Все доступные объявления есть в списке ниже.",
          "Map unavailable. All available notices are listed below.",
        )}
      </p>
    );
  return (
    <figure>
      <section
        ref={container}
        className="district-map"
        aria-label={t("Объявления по районам", "Notices by district")}
      />
      <figcaption>
        <small>
          {attribution} ·{" "}
          <a href="https://leafletjs.com/" rel="noreferrer">
            Leaflet
          </a>
        </small>
      </figcaption>
    </figure>
  );
}
