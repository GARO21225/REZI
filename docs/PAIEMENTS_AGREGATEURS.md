# REZI — Paiement par agrégateur (CinetPay, PayDunya)

## Pourquoi un agrégateur

Un agrégateur regroupe **Orange Money, MTN MoMo, Moov Money, Wave et les cartes bancaires** derrière un seul
contrat et une seule intégration. La personne choisit son moyen sur la page de paiement sécurisée de
l'agrégateur, puis revient sur REZI. C'est plus simple que de signer un contrat avec chaque opérateur
(intégrations directes Orange / MTN / Wave, toujours disponibles dans REZI).

| | CinetPay | PayDunya |
|---|---|---|
| Moyens en Côte d'Ivoire | Orange, MTN, Moov, Wave, cartes | Mobile Money, cartes |
| Bac à sable (essais sans argent) | non (petits montants réels) | oui (`PAYDUNYA_MODE=test`) |
| Intégration REZI | API v2 (`api-checkout.cinetpay.com`) | API HTTP/JSON v1 (`app.paydunya.com`) |

Frais et délais de reversement : à demander à chaque agrégateur (ils se négocient selon le volume). REZI ne
les invente pas : `CINETPAY_FRAIS_CLIENT` / `PAYDUNYA_FRAIS_CLIENT` fixent seulement ce que REZI ajoute au
client (0 par défaut = REZI absorbe la commission).

## Sécurité (identique aux opérateurs)

- Une notification de l'agrégateur ne confirme **jamais** un paiement par son contenu : REZI redemande le statut
  à l'agrégateur avec ses clés (`/v2/payment/check` CinetPay, `checkout-invoice/confirm/<jeton>` PayDunya).
- Le montant confirmé doit être exactement celui attendu, sinon : vérification manuelle (journal d'audit).
- CinetPay : si `CINETPAY_SECRET_KEY` est renseignée, l'en-tête `x-token` (HMAC-SHA256) est vérifié en plus.
- Notifications d'un agrégateur non configuré : refusées (403). Clés : Administration → Paramètres (chiffrées en base) ou `.env` du serveur, jamais dans le code.

## Activation

1. Ouvrir un compte marchand (CinetPay : https://cinetpay.com — PayDunya : https://paydunya.com) et récupérer
   les clés (CinetPay : espace marchand → Intégrations ; PayDunya : Intégrer notre API → application).
2. Dans l'application : **Administration → ⚙️ Paramètres** (compte administrateur). Renseigner « Adresse
   publique du site » et « Adresse publique de l'API » (`https://204.168.229.74:8081`), les clés CinetPay et/ou
   PayDunya, puis « Paiement en ligne » = `live`. Enregistrer : pris en compte en moins de 30 s, sans redémarrage.
   Les clés sont chiffrées en base et ne sont jamais réaffichées. (Le fichier `.env` reste possible : une case
   laissée vide dans Paramètres utilise la valeur de `.env`.)
3. Le moyen apparaît alors tout seul dans « Payer avec » (il n'est proposé que si sa configuration est complète).
4. Adresses à déclarer chez l'agrégateur si demandé :
   - notification CinetPay : `https://204.168.229.74:8081/api/paiements/webhook/cinetpay`
   - notification PayDunya (IPN) : `https://204.168.229.74:8081/api/paiements/webhook/paydunya`

## État

Écrit d'après le SDK Python officiel PayDunya (1.0.7) et plusieurs SDK CinetPay concordants, testé
automatiquement (`backend/tests/test_agregateurs.py`), **non vérifié avec un compte marchand réel**.
Avant de l'annoncer : un paiement en bac à sable PayDunya, puis un vrai paiement de petit montant par
agrégateur, en vérifiant que la réservation passe « confirmée ».
