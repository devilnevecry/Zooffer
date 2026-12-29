import { useQuery } from "@tanstack/react-query";
import {
  Cat,
  ChevronRight,
  Dog,
  FileLock2,
  LockKeyhole,
  PenLine,
  Plus,
  ShieldCheck,
} from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  api,
  formatDate,
  label,
  type Model,
  params,
  petsQuery,
  refresh,
  t,
  take,
  upload,
} from "./client";
import { Badge, Busy, Confirm, Empty, Picture, Remote, Title, useAction, useApp } from "./ui";

export function PetPhoto({ pet }: { pet: Model<"MyPet"> }) {
  const Icon = pet.species === "dog" ? Dog : Cat;
  return pet.media_id ? (
    <img className="avatar" src={`/api/v1/media/${pet.media_id}`} alt="" />
  ) : (
    <span className="avatar">
      <Icon />
    </span>
  );
}
export function age(months: number) {
  const y = Math.floor(months / 12);
  return [y ? `${y} ${t("г.", "yr")}` : "", months % 12 || !y ? `${months % 12} ${t("мес.", "mo")}` : ""]
    .join(" ")
    .trim();
}
export function Pets() {
  const { refData } = useApp();
  const pets = useQuery(petsQuery);
  const add = (
    <Link className="primary" to="/app/pets/new">
      <Plus />
      {t("Добавить питомца", "Add a pet")}
    </Link>
  );
  return (
    <>
      <Title>{t("Мои питомцы", "My pets")}</Title>
      <Remote query={pets}>
        {(items) =>
          items.length ? (
            <>
              <div className="panel">
                {items.map((p) => (
                  <Link key={p.id} to={`/app/pets/${p.id}`} className="item">
                    <PetPhoto pet={p} />
                    <div>
                      <h2>{p.name}</h2>
                      <p>
                        {label(refData.breeds.find((b) => b.id === p.breed))} · {age(p.age_months)}
                      </p>
                      <Badge state={p.state} />
                    </div>
                    <ChevronRight />
                  </Link>
                ))}
              </div>
              {add}
            </>
          ) : (
            <Empty
              icon={Dog}
              title={t("Добавьте первого питомца", "Add your first pet")}
              text={t(
                "Расскажите о собаке или кошке. Анкета останется закрытой, пока вы не включите подбор.",
                "Tell us about your dog or cat. The profile stays private until you opt into matching.",
              )}
            >
              {add}
            </Empty>
          )
        }
      </Remote>
    </>
  );
}

export function PetRoute({ edit = false }: { edit?: boolean }) {
  const { id = "" } = useParams();
  const pet = useQuery({
    queryKey: ["pet", id],
    queryFn: () => take(api.GET("/api/v1/pets/{item}", params(id))),
  });
  return (
    <Remote query={pet}>{(data) => (edit ? <PetForm pet={data} /> : <Details pet={data} />)}</Remote>
  );
}
export function PetForm({ pet }: { pet?: Model<"MyPet"> }) {
  const { refData } = useApp();
  const [species, setSpecies] = useState<Model<"Species">>(pet?.species ?? "dog");
  const [file, pick] = useState<File | null>(null);
  const [remove, clear] = useState(false);
  const [key] = useState(() => crypto.randomUUID());
  const action = useAction();
  const navigate = useNavigate();
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    void action.run(async () => {
      const media = file ? await upload(file, "photo") : remove ? null : pet?.media_id;
      const value: Omit<Model<"Create">, "key"> = {
        name: String(data.get("name")),
        species,
        breed: String(data.get("breed")),
        sex: data.get("sex") as Model<"Sex">,
        born: String(data.get("born")),
        size: data.get("size") as Model<"Size">,
        notes: String(data.get("notes")),
        intact: data.has("intact"),
        friendship: data.has("friendship"),
        breeding: data.has("breeding"),
        media_id: media,
      };
      const result = pet
        ? await take(
            api.PATCH("/api/v1/pets/{item}", {
              ...params(pet.id),
              body: { ...value, revision: pet.revision },
            }),
          )
        : await take(api.POST("/api/v1/pets", { body: { ...value, key } }));
      refresh("pets", "pet", "discovery", "matches");
      navigate(`/app/pets/${result.id}`, { replace: true });
    });
  }
  return (
    <>
      <Title back={pet ? `/app/pets/${pet.id}` : "/app/pets"}>
        {pet ? t("Изменить анкету", "Edit profile") : t("Новый питомец", "New pet")}
      </Title>
      <form className="panel stack" onSubmit={save}>
        <div className="segment">
          {(["dog", "cat"] as const).map((s) => (
            <button key={s} type="button" aria-pressed={species === s} onClick={() => setSpecies(s)}>
              {s === "dog" ? (
                <>
                  <Dog />
                  {t("Собака", "Dog")}
                </>
              ) : (
                <>
                  <Cat />
                  {t("Кошка", "Cat")}
                </>
              )}
            </button>
          ))}
        </div>
        <div className="fields">
          <label>
            {t("Кличка", "Pet name")}
            <input required name="name" maxLength={40} defaultValue={pet?.name} />
          </label>
          <label>
            {t("Порода", "Breed")}
            <select
              required
              name="breed"
              key={species}
              defaultValue={pet?.species === species ? pet.breed : ""}
            >
              <option value="">{t("Выберите породу", "Choose a breed")}</option>
              {refData.breeds
                .filter((b) => b.species === species)
                .map((b) => (
                  <option key={b.id} value={b.id}>
                    {label(b)}
                  </option>
                ))}
            </select>
          </label>
          <label>
            {t("Дата рождения", "Birth date")}
            <input
              type="date"
              name="born"
              required
              min="1900-01-01"
              max={new Date().toISOString().slice(0, 10)}
              defaultValue={pet?.born}
            />
            <small>{t("Другие увидят только возраст.", "Others see only the age.")}</small>
          </label>
          <label>
            {t("Пол", "Sex")}
            <select name="sex" defaultValue={pet?.sex ?? "unknown"}>
              <option value="unknown">{t("Не указан", "Unspecified")}</option>
              <option value="female">{t("Самка", "Female")}</option>
              <option value="male">{t("Самец", "Male")}</option>
            </select>
          </label>
          <label>
            {t("Размер", "Size")}
            <select name="size" required defaultValue={pet?.size ?? ""}>
              <option value="">{t("Выберите", "Choose")}</option>
              <option value="small">{t("Маленький", "Small")}</option>
              <option value="medium">{t("Средний", "Medium")}</option>
              <option value="large">{t("Крупный", "Large")}</option>
            </select>
          </label>
        </div>
        <label>
          {t("Характер и привычки", "Personality and habits")}
          <textarea rows={3} name="notes" maxLength={500} defaultValue={pet?.notes} />
          <small>{t("Без контактов и адресов.", "Leave out contact details and addresses.")}</small>
        </label>
        {pet?.media_id && (
          <label className="tick">
            <input type="checkbox" checked={remove} onChange={(e) => clear(e.target.checked)} />
            {t("Убрать текущее фото из анкеты", "Remove current profile picture")}
          </label>
        )}
        <Picture onPick={pick} />
        <fieldset>
          <legend>{t("Участие в подборе", "Matching choices")}</legend>
          <p>
            {t(
              "Имя, фото и описание будут видны другим участникам выбранного режима после проверки. Отзовите согласие, сняв отметку.",
              "After review, participants in the selected mode can see the name, picture and description. Uncheck to withdraw.",
            )}
          </p>
          <label className="tick">
            <input type="checkbox" name="friendship" defaultChecked={pet?.friendship} />
            {t("Показать анкету для дружбы", "Show profile for friendship")}
          </label>
          {refData.breeding ? (
            <>
              <label className="tick">
                <input type="checkbox" name="intact" defaultChecked={pet?.intact} />
                {t("Питомец не стерилизован и не кастрирован", "Pet is neither spayed nor neutered")}
              </label>
              <label className="tick">
                <input type="checkbox" name="breeding" defaultChecked={pet?.breeding} />
                {t(
                  "Согласен на подбор пары для вязки после проверки",
                  "I consent to breeding introductions after review",
                )}
              </label>
            </>
          ) : (
            <small>
              {t(
                "Подбор для вязки закрыт до утверждения правил.",
                "Breeding introductions await approved rules.",
              )}
            </small>
          )}
        </fieldset>
        {pet && (
          <div className="notice">
            {t(
              "Изменение анкеты прекращает прежние знакомства. Для показа потребуется новая проверка.",
              "Editing closes previous introductions. A new review is required before sharing.",
            )}
          </div>
        )}
        {action.feedback}
        <Busy busy={action.busy}>{t("Сохранить анкету", "Save profile")}</Busy>
      </form>
    </>
  );
}

export function gateName(key: string) {
  const labels: Record<string, string> = {
    consent: t("Нет согласия на подбор", "Consent not granted"),
    pending_review: t("Анкета на проверке", "Profile under review"),
    not_public: t("Анкета скрыта", "Profile hidden"),
    disabled: t("Подбор для вязки временно закрыт", "Breeding introductions are closed"),
    policy: t("Нет действующих правил для этой породы", "No active policy for the breed"),
    reproductive_status: t(
      "Не подтверждены пол и репродуктивный статус",
      "Sex or reproductive status missing",
    ),
    age: t("Возраст вне разрешённого диапазона", "Age outside the permitted range"),
    proof: t("Нужны действующие документы", "Current documents required"),
  };
  return labels[key] ?? key;
}
function Details({ pet }: { pet: Model<"MyPet"> }) {
  const { refData } = useApp();
  const action = useAction();
  const navigate = useNavigate();
  const [file, pick] = useState<File | null>(null);
  const media = pet.media_id;
  const path = params(pet.id);
  return (
    <>
      <Title
        back="/app/pets"
        action={
          <Link
            to={`/app/pets/${pet.id}/edit`}
            className="icon-button"
            aria-label={t("Редактировать", "Edit")}
          >
            <PenLine />
          </Link>
        }
      >
        {pet.name}
      </Title>
      <section className="panel stack">
        {media ? (
          <img className="pet-image" alt={pet.name} src={`/api/v1/media/${media}`} />
        ) : (
          <PetPhoto pet={pet} />
        )}
        <div className="row">
          <Badge state={pet.state} />
          <b>
            {label(refData.breeds.find((b) => b.id === pet.breed))} · {age(pet.age_months)}
          </b>
        </div>
        {pet.notes && <p>{pet.notes}</p>}
        <p>
          {t("Дата рождения", "Birth date")} · {formatDate(pet.born, false)}
        </p>
        {pet.state === "rejected" && <p className="notice bad">{pet.reason}</p>}
        <p className="row">
          <LockKeyhole />
          {pet.friendship
            ? t("Дружба выбрана", "Friendship selected")
            : t("Дружба выключена", "Friendship off")}
        </p>
        <Link className="primary" to={`/app/discover?pet=${pet.id}`}>
          {t("Перейти к подбору", "Find companions")}
        </Link>
      </section>
      <section className="panel stack">
        <h2 className="row">
          <ShieldCheck />
          {t("Допуск к подбору пары", "Breeding introductions")}
        </h2>
        {pet.exclusions.length ? (
          <ul>
            {pet.exclusions.map((x) => (
              <li key={x}>{gateName(x)}</li>
            ))}
          </ul>
        ) : (
          <p>
            {t(
              "Условия выполнены. Обсудите решение с ветеринаром.",
              "Requirements met. Consult a veterinarian before deciding.",
            )}
          </p>
        )}
        {pet.proof_status && (
          <div>
            <Badge state={pet.proof_status} />
            {pet.proof_expires && (
              <p>
                {t("Срок до", "Valid until")} {formatDate(pet.proof_expires)}
              </p>
            )}
            <p>{pet.proof_reason}</p>
          </div>
        )}
        {pet.policy && pet.breeding && (
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              void action.run(
                async () => {
                  if (!file || !pet.policy) return;
                  const id = await upload(file, "proof");
                  await take(
                    api.POST("/api/v1/pets/{item}/proofs", {
                      ...path,
                      body: { media_id: id, policy: pet.policy, revision: pet.revision, consent: true },
                    }),
                  );
                  refresh("pet", "pets");
                },
                t("Передано на проверку", "Submitted for review"),
              );
            }}
          >
            <p>
              {t("Проверяются", "Checks")} · {pet.required_checks.join(", ")}
            </p>
            <Picture title={t("Снимок документа", "Document image")} required onPick={pick} />
            <label className="tick">
              <input type="checkbox" required />
              {t(
                "Разрешаю проверяющему открыть документ",
                "I authorize the reviewer to access this document",
              )}
            </label>
            <Busy busy={action.busy}>
              <FileLock2 />
              {t("На проверку", "Submit for review")}
            </Busy>
          </form>
        )}
        {pet.proof_id && (
          <button
            type="button"
            onClick={() =>
              void action.run(async () => {
                await take(api.DELETE("/api/v1/pets/{item}/proofs", path));
                refresh("pet", "pets");
              })
            }
          >
            {t("Отозвать документ", "Withdraw evidence")}
          </button>
        )}
      </section>
      {action.feedback}
      <Confirm
        title={t("Удалить анкету", "Delete pet profile")}
        body={t(
          "Знакомства и переписки этого питомца будут удалены.",
          "This removes the pet’s introductions and conversations.",
        )}
        busy={action.busy}
        action={() =>
          void action.run(async () => {
            await take(api.DELETE("/api/v1/pets/{item}", path));
            refresh("pets", "matches");
            navigate("/app/pets", { replace: true });
          })
        }
      />
    </>
  );
}
