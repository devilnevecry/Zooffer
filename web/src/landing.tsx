import { useState } from "react";
import { type User } from "./api";
import { A, Logo, Icon, Mascot } from "./ui";
import { nav, sections } from "./navigation";
import type { ReactNode } from "react";
export function Landing() {
  return (
    <>
      <header className="site-top">
        <Logo />
        <div className="desktop-links">
          <a href="#how">Как устроено</a>
          <a href="#community">Сообщество</a>
          <A to="/app">Лента</A>
        </div>
        <A cls="btn ink" to="/login">
          Войти <Icon name="arrow" size={18} />
        </A>
      </header>
      <main className="landing">
        <div className="hero-label">
          <span>НЕ ПРОСТО ЗНАКОМСТВА</span>
          <span>ДЛЯ ТЕХ, КТО С ХВОСТОМ © 2026</span>
        </div>
        <section className="hero">
          <div className="hero-art">
            <span className="corner tl" />
            <span className="corner br" />
            <Mascot />
            <span className="sticker">
              СВОИ
              <br />
              РЯДОМ!
            </span>
          </div>
          <div className="hero-copy">
            <span className="oval">Привет, человек.</span>
            <h1>
              У каждого
              <br />
              свой <i>хвост.</i>
            </h1>
            <p>
              Найдите подходящую пару питомцу. Ответственные знакомства, истории
              и люди, которые понимают.
            </p>
            <A to="/register" cls="btn yellow">
              Найти пару <Icon name="arrow" />
            </A>
          </div>
        </section>
        <section className="statement" id="how">
          <span className="kicker">01 / ЗНАКОМСТВА</span>
          <h2>
            Большая любовь.
            <br />
            Ответственный выбор.
          </h2>
          <p>
            Создайте анкету питомца. Знакомьтесь с подходящими животными,
            обсуждайте здоровье и родословную с владельцами. Вязка не должна
            быть импульсивной: решение — после консультации с ветеринаром.
          </p>
          <A to="/app/discovery" cls="btn outline">
            Смотреть подборки <Icon name="heart" />
          </A>
        </section>
        <section className="section-list" id="community">
          <span className="kicker">02 / ЖИЗНЬ ВОКРУГ</span>
          <h2>Своё комьюнити.</h2>
          <div className="tiles">
            {sections.map(([p, l, d]) => (
              <A to={p} cls="tile" key={p}>
                <Icon name="paw" />
                <h3>{l}</h3>
                <p>{d}</p>
                <Icon name="arrow" />
              </A>
            ))}
          </div>
        </section>
        <footer>
          <Logo />
          <p>Берегите себя и своих хвостатых.</p>
          <A to="/terms">Правила</A>
          <A to="/privacy">Приватность</A>
          <A to="/support">Помощь</A>
        </footer>
      </main>
    </>
  );
}
export function Shell({
  user,
  path,
  children,
  onLogout,
}: {
  user: User;
  path: string;
  children: ReactNode;
  onLogout: () => void;
}) {
  const [menu, M] = useState(false);
  return (
    <div className="shell">
      <aside className="side">
        <Logo />
        <span className="side-caption">ВАШ ZOO-КРУГ</span>
        <nav>
          {nav.map(([p, l, i]) => (
            <A key={p} to={p} cls={"nav-link " + (path === p ? "active" : "")}>
              <Icon name={i} />
              {l}
            </A>
          ))}
        </nav>
        <div className="side-caption">СООБЩЕСТВО</div>
        <nav>
          {sections.map(([p, l]) => (
            <A
              to={p}
              key={p}
              cls={"nav-link compact " + (p === path ? "active" : "")}
            >
              {l}
            </A>
          ))}
        </nav>
        <A to="/app/premium" cls="premium-link">
          <Icon name="star" /> Zooffer Plus
        </A>
        {user.role === "admin" && (
          <A to="/app/admin" cls="nav-link">
            Модерация
          </A>
        )}
        <button className="plain logout" onClick={onLogout}>
          Выйти
        </button>
      </aside>
      <main className="app-main">
        <header className="app-top">
          <div className="mobile-brand">
            <Logo />
          </div>
          <span className="location">
            <Icon name="pin" size={17} />
            {user.city || "Ваш город"}
          </span>
          <div className="app-top-actions">
            <A to="/app/pets" cls="btn outline small">
              Мои питомцы <Icon name="paw" size={17} />
            </A>
            <button
              className="plain mobile-menu"
              aria-label="Открыть меню"
              onClick={() => M(!menu)}
            >
              <Icon name="menu" />
            </button>
          </div>
        </header>
        {menu && (
          <div className="mobile-drawer">
            {sections.map(([p, l]) => (
              <div onClick={() => M(false)} key={p}>
                <A to={p}>{l}</A>
              </div>
            ))}
            <A to="/app/premium">Zooffer Plus</A>
            {user.role === "admin" && <A to="/app/admin">Модерация</A>}
          </div>
        )}
        <div
          className={
            "page " + (path === "/app/discovery" ? "discovery-page" : "")
          }
        >
          {children}
        </div>
      </main>
      <aside className="right">
        <div className="right-hero">
          <Mascot small />
          <span className="kicker">ДОБРО ПОЖАЛОВАТЬ</span>
          <h3>
            {user.name},<br />
            свои рядом.
          </h3>
        </div>
        <div className="right-links">
          <span className="kicker">БЫСТРЫЙ ПЕРЕХОД</span>
          <A to="/app/lost">
            Помочь потеряшке <Icon name="arrow" size={18} />
          </A>
          <A to="/app/pets">
            Добавить питомца <Icon name="arrow" size={18} />
          </A>
          <A to="/app/nearby">
            Встречи рядом <Icon name="arrow" size={18} />
          </A>
        </div>
        <div className="right-foot">
          <A to="/terms">Правила</A> · <A to="/privacy">Приватность</A>
        </div>
      </aside>
      <nav className="bottom" aria-label="Основная навигация">
        {nav.map(([p, l, i]) => (
          <A to={p} key={p} cls={p === path ? "active" : ""}>
            <Icon name={i} />
            <span>{l}</span>
          </A>
        ))}
      </nav>
    </div>
  );
}
export function Legal({ privacy }: { privacy: boolean }) {
  return (
    <main className="legal">
      <Logo />
      <h1>{privacy ? "Приватность" : "Правила использования"}</h1>
      <div className="note">
        Проектная версия 2026-12-v2. Оператору необходимо проверить и
        опубликовать юридические условия перед открытием регистрации.
      </div>
      <h2>Благополучие животных</h2>
      <p>
        Объявления и предложения не заменяют проверку ветеринаром. Не публикуйте
        данные других людей, не допускайте жестокого обращения и не скрывайте
        сведения о здоровье.
      </p>
      <h2>Обработка данных</h2>
      <p>
        Публичные сведения ограничены профилем и городом; сообщения доступны
        только участникам. Запрос на экспорт и удаление доступен в профиле.
      </p>
      <A to="/" cls="btn yellow">
        Вернуться
      </A>
    </main>
  );
}
export function NotFound() {
  return (
    <main className="lost404">
      <Logo />
      <div>
        <Mascot />
        <h1>
          404<span>?</span>
        </h1>
        <h2>Хвост потерял страницу.</h2>
        <p>Такого адреса нет. Но всё остальное на месте.</p>
        <A to="/" cls="btn yellow">
          На главную <Icon name="arrow" />
        </A>
      </div>
    </main>
  );
}
