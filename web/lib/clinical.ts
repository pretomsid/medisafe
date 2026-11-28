/**
 * Conservative flags for brand comparison. These never block information; they add a caution that
 * switching brands needs a clinician's or pharmacist's agreement.
 */

const MODIFIED_RELEASE = /\b(SR|ER|XR|XL|MR|CR|LA|DR|retard|extended|sustained|modified|delayed|controlled|prolonged)\b/i;

/** Medicines where small differences between products can matter (narrow therapeutic index). */
const NARROW_INDEX = [
  "warfarin", "levothyroxine", "phenytoin", "carbamazepine", "digoxin", "lithium", "tacrolimus", "ciclosporin",
  "cyclosporine", "theophylline", "valproate", "valproic", "sodium valproate", "lamotrigine", "clozapine",
  "aminophylline", "mycophenolate", "sirolimus", "everolimus",
];

export function substitutionCautions(form: string, generic: string) {
  const out: string[] = [];
  if (MODIFIED_RELEASE.test(form))
    out.push("This is a modified-release product. Release characteristics can differ between brands even at the same strength.");
  const g = generic.toLowerCase();
  if (NARROW_INDEX.some((n) => g.includes(n)))
    out.push(`${generic} has a narrow therapeutic range. Small differences between products can matter, so brands should only be switched under medical supervision.`);
  return out;
}
