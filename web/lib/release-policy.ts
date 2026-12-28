/** Public UI guard; backend publication rules are authoritative. Default to the adoption pilot. */
export const COMMERCIAL_LISTINGS_ENABLED =
  process.env.NEXT_PUBLIC_ENABLE_ANIMAL_COMMERCIAL_LISTINGS === "true";

export function publicPurposeEnabled(value: string): boolean {
  return (
    value === "adoption" ||
    value === "rehoming" ||
    (COMMERCIAL_LISTINGS_ENABLED && ["sale", "mating", "breeding_pedigree"].includes(value))
  );
}
