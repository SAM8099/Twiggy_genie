export const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
export const ALLERGENS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"];
export const DIETS = [
  ["veg", "Vegetarian"],
  ["eggetarian", "Eggetarian"],
  ["jain", "Jain"],
  ["nonveg", "Non-veg"],
];

// Shared by signup and the profile page. `value` is the form state, `onChange` updates it.
export default function ProfileFields({ value, onChange }) {
  const set = (key, v) => onChange({ ...value, [key]: v });
  const toggle = (a) =>
    set("allergens", value.allergens.includes(a) ? value.allergens.filter((x) => x !== a) : [...value.allergens, a]);
  return (
    <>
      <label>Diet
        <select value={value.diet} onChange={(e) => set("diet", e.target.value)}>
          {DIETS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </label>
      <fieldset>
        <legend>Allergens</legend>
        <div className="chips">
          {ALLERGENS.map((a) => (
            <label key={a} className="chip">
              <input type="checkbox" checked={value.allergens.includes(a)} onChange={() => toggle(a)} />
              {a.replace("_", " ")}
            </label>
          ))}
        </div>
      </fieldset>
      <label>City
        <select value={value.city} onChange={(e) => set("city", e.target.value)}>
          {CITIES.map((c) => <option key={c}>{c}</option>)}
        </select>
      </label>
      <label>Delivery address
        <input required value={value.address} onChange={(e) => set("address", e.target.value)} />
      </label>
      <label>Usual budget (₹)
        <input type="number" min="1" required value={value.budget}
          onChange={(e) => set("budget", Number(e.target.value))} />
      </label>
    </>
  );
}
