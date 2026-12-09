import type { ArtProfile, Sampling } from "./data";

export function ProfileField({ value, change }: { value?: ArtProfile; change: (v: ArtProfile) => void }) {
  return (
    <label className="field">
      Art profile
      <select
        aria-label="Art profile"
        value={value ?? "pixel-art"}
        onChange={(e) => change(e.target.value as ArtProfile)}
      >
        <option value="pixel-art">Pixel Art</option>
        <option value="hand-painted">Hand Painted</option>
        <option value="vector">Vector</option>
      </select>
    </label>
  );
}
export function SamplingField({ value, change, label="Texture sampling" }: { label?:string; value?: Sampling; change: (v: Sampling) => void }) {
  return (
    <label className="field">
      {label}
      <select
        aria-label={label}
        value={value ?? "inherit"}
        onChange={(e) => change(e.target.value as Sampling)}
      >
        <option value="inherit">Use project profile</option>
        <option value="nearest">Nearest · crisp pixels</option>
        <option value="linear">Linear · smooth artwork</option>
      </select>
    </label>
  );
}
