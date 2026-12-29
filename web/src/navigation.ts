import { useState, useEffect } from "react";
const route = () => location.pathname;
export const nav = [
  ["/app", "Лента", "home"],
  ["/app/discovery", "Знакомства", "heart"],
  ["/app/matches", "Чаты", "chat"],
  ["/app/nearby", "Рядом", "pin"],
  ["/app/profile", "Профиль", "user"],
];
export const sections = [
  ["/app/lost", "Потеряшки", "Помочь найти питомца"],
  ["/app/places", "Места", "Куда можно с хвостом"],
  ["/app/services", "Специалисты", "Здоровье и забота"],
  ["/app/shelters", "Приюты", "Те, кому нужен дом"],
  ["/app/events", "События", "Встречи рядом"],
  ["/app/market", "Маркет", "Каталог полезного"],
  ["/app/groups", "Группы", "Свои по городу и породе"],
];
export function usePath() {
  const [p, set] = useState(route);
  useEffect(() => {
    const f = () => set(route());
    addEventListener("popstate", f);
    return () => removeEventListener("popstate", f);
  }, []);
  return p;
}
export function go(p: string) {
  history.pushState({}, "", p);
  dispatchEvent(new PopStateEvent("popstate"));
  scrollTo(0, 0);
}
