import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link } from "react-router";

import { api } from "../api/client";
import { unwrap } from "../api/errors";
import { PREMISE_TYPES, type PremiseType } from "../api/types";
import { BookingList } from "../components/BookingList";
import { ErrorText } from "../components/ErrorText";
import { PremiseCard } from "../components/PremiseCard";
import { Empty } from "../components/States";
import { en } from "../i18n/en";

const EMPTY = {
  premise_type: "apartments" as PremiseType,
  description: "",
  contact_number: "",
  street: "",
  city: "",
  district: "",
  house_number: "",
  area: "",
  rooms: "1",
  floor: "",
  price: "",
};

export function LandlordPage() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState(EMPTY);
  const t = en.landlord;

  const premises = useQuery({
    queryKey: ["my-premises"],
    queryFn: async () => unwrap(await api.GET("/api/users/me/premises")),
  });
  const bookings = useQuery({
    queryKey: ["landlord-bookings"],
    queryFn: async () => unwrap(await api.GET("/api/users/me/premises/bookings")),
  });

  const create = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/premises/new", {
          body: {
            premise_data: {
              premise_type: form.premise_type,
              description: form.description || null,
              contact_number: form.contact_number,
            },
            address: {
              street: form.street,
              city: form.city,
              district: form.district,
              house_number: Number(form.house_number),
            },
            features: {
              area: Number(form.area),
              rooms: Number(form.rooms),
              floor: form.floor ? Number(form.floor) : null,
              price: form.price, // text, so the server parses the exact decimal
            },
          },
        }),
      ),
    onSuccess: () => {
      setForm(EMPTY);
      void queryClient.invalidateQueries({ queryKey: ["my-premises"] });
    },
  });

  const field = (key: keyof typeof EMPTY) => ({
    value: form[key],
    onChange: (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value }),
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    create.mutate();
  }

  return (
    <>
      <h1>{t.title}</h1>
      {premises.data?.length === 0 && <Empty>{t.noPremises}</Empty>}
      <div className="grid">
        {premises.data?.map((p) => (
          <div key={p.id}>
            <PremiseCard premise={p} />
            <Link className="card-action" to={`/landlord/premises/${p.id}/photos`}>
              {t.managePhotos(p.photos.length)}
            </Link>
          </div>
        ))}
      </div>

      <h2>{t.bookingsTitle}</h2>
      {bookings.data?.length === 0 && <Empty>{t.noBookings}</Empty>}
      {bookings.data && <BookingList bookings={bookings.data} />}

      <h2>{t.createTitle}</h2>
      <form className="card form-grid" onSubmit={submit}>
        <label>
          {en.search.type}
          <select
            value={form.premise_type}
            onChange={(e) => setForm({ ...form, premise_type: e.target.value as PremiseType })}
          >
            {PREMISE_TYPES.map((type) => (
              <option key={type} value={type}>
                {en.premiseTypes[type]}
              </option>
            ))}
          </select>
        </label>
        <label>
          {en.search.city}
          <input required {...field("city")} />
        </label>
        <label>
          {en.search.district}
          <input required {...field("district")} />
        </label>
        <label>
          {t.street}
          <input required {...field("street")} />
        </label>
        <label>
          {t.houseNumber}
          <input type="number" min="1" required {...field("house_number")} />
        </label>
        <label>
          {en.search.areaMin.replace(" from", "")}
          <input type="number" min="1" step="any" required {...field("area")} />
        </label>
        <label>
          {en.premise.rooms}
          <input type="number" min="1" step="1" required {...field("rooms")} />
        </label>
        <label>
          {t.floor}
          <input type="number" step="1" {...field("floor")} />
        </label>
        <label>
          {t.pricePerNight}
          <input type="number" min="0.01" step="0.01" required {...field("price")} />
        </label>
        <label>
          {t.contact}
          <input type="tel" maxLength={12} required {...field("contact_number")} />
        </label>
        <label className="wide">
          {t.description}
          <textarea rows={3} {...field("description")} />
        </label>
        <ErrorText error={create.error} />
        <div className="form-actions">
          <button type="submit" disabled={create.isPending}>
            {create.isPending ? t.creating : t.create}
          </button>
        </div>
      </form>
    </>
  );
}
