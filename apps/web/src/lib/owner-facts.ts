/**
 * Facts only the Product Owner can supply. Terms, privacy, refund and support pages read them here.
 *
 * Keep a value `null` until the owner confirms it: the pages then say "Chưa được công bố".
 * Never fill in a guess, a placeholder company, or a promise nobody has approved.
 */
export interface OwnerFacts {
  /** Registered name of the person or company that operates ADORA. */
  operatorName: string | null;
  /** Tax or business registration number. */
  registrationNumber: string | null;
  address: string | null;
  supportEmail: string | null;
  supportPhone: string | null;
  /** For example "9:00–17:00, thứ Hai đến thứ Sáu". */
  supportHours: string | null;
  /** Who answers requests to see, correct or delete personal data. */
  privacyContact: string | null;
  /** How long personal data is kept after an account is no longer used. */
  dataRetention: string | null;
  /** When a customer may get the service fee back. */
  refundConditions: string | null;
  /** How long a refund takes once approved. */
  refundTimeframe: string | null;
  /** The date the owner approved these pages, as shown to customers. */
  effectiveDate: string | null;
}

export const OWNER_FACTS: OwnerFacts = {
  operatorName: null,
  registrationNumber: null,
  address: null,
  supportEmail: null,
  supportPhone: null,
  supportHours: null,
  privacyContact: null,
  dataRetention: null,
  refundConditions: null,
  refundTimeframe: null,
  effectiveDate: null,
};

export const UNPUBLISHED = "Chưa được công bố";

export const ownerFact = (value: string | null): string => value?.trim() || UNPUBLISHED;
