// Soru-Cevap notlarının gösterim koşulları (api-contract v1.15; FR-10, NFR-07).
import type { AskResponse } from "../types";

/** Cevap "bulunamadı" mı (sabit sunucu cümlesi; kaynak listesi yok). */
export function isNotFound(response: Pick<AskResponse, "mode" | "found">): boolean {
  return response.mode === "not_found" || !response.found;
}

/**
 * v1.15: cevaptaki yokluk iddiası ("bulunamadı", "not mentioned") için kapsam notu gösterilsin mi.
 * Yalnızca bulunan cevapta ve sunucu açıkça `absence_claim: true` dediğinde. Eski sunucuda alan
 * yoktur (`undefined`) → not gösterilmez; "bulunamadı" cümlesi zaten kapsamlıdır → gösterilmez.
 */
export function showAbsenceNote(response: Pick<AskResponse, "mode" | "found" | "absence_claim">): boolean {
  return !isNotFound(response) && response.absence_claim === true;
}
