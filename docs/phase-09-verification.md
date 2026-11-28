# Phase 09 — Vérification des entreprises et des identités

## 09A — Socle KYB (candidat de développement)

- Dossier administratif privé, indépendant des informations publiques.
- Accès propriétaire uniquement, lecture et demande de correction réservées au superadministrateur authentifié avec MFA.
- Brouillon, soumission verrouillée, correction motivée, versionnement optimiste.
- Notification générique à l'administration à la soumission, notification au responsable à la demande de correction.
- Activation d'une compagnie PENDING réservée à l'approbation atomique du dossier via 09B.
- Les compagnies déjà VERIFIED conservent leur état historique. Le traitement de leur régularisation doit être décidé avant déploiement commercial.
- Les champs de contact sont déclaratifs, non vérifiés par OTP. Les données administratives sont dans PostgreSQL ; le chiffrement au repos, la rétention et les sauvegardes doivent être validés avant la production.
- La migration 0012 crée une table, sans modifier les anciens dossiers ou comptes.

## 09B — Pièces justificatives et approbation (candidat de développement)

- JPEG/PNG uniquement, 2 Mio maximum, résolution limitée, images décodées et réencodées sans métadonnées. PDF et autres formats refusés ; aucun antivirus externe n'est encore raccordé.
- Six scans requis (RCCM, NIF, transport, identité recto et verso, siège), mandat facultatif selon le cas. Politique documentaire à confirmer avant lancement.
- Chiffrement authentifié Fernet dans PostgreSQL, lié au dossier et au type de pièce. Pas de média public. Le téléchargement est limité au propriétaire ou au superadmin MFA ; les consultations administratives réussies sont journalisées.
- Dossier soumis verrouillé ; chaque dépôt modifie la révision. Approbation explicite de toutes les pièces, contrôle de la révision, vérification de la lisibilité cryptographique et activation atomique. Les informations publiques (nom commercial, ville, adresse, RCCM) sont synchronisées à la décision.
- En local, la clé est dérivée de DJANGO_SECRET_KEY si SIRAGO_KYB_KEY est absent. En production, SIRAGO_KYB_KEY est obligatoire pour les opérations documentaires ; générer une clé Fernet indépendante, la transmettre au conteneur et conserver une sauvegarde sécurisée hors base. Ne pas changer de clé sans procédure de rechiffrement. La configuration proxy doit permettre un dépôt multipart de 2 Mio plus en-têtes.
- Les dossiers textuels ne sont pas chiffrés au niveau applicatif ; chiffrement du volume et des sauvegardes, rétention, rotation de clé, contrôle antivirus et validation juridique restent à traiter avant production.
- Migration 0013 : table des justificatifs, sans effacement de données. Les compagnies historiquement validées restent actives ; régularisation à planifier.

## Étapes restantes (non livrées)


09C : fiche individuelle des agents, affectations et permissions par gare.
09D : création administrative et invitations à usage unique pour les comptes compagnie et voyageur.
09E : MFA obligatoire des responsables, révocation des sessions et contrôles d'accès.
09F : notifications administratives et journal d'audit étendus.
09G : recette, tests d'isolation, de concurrence et de sécurité.
09H : fusion après validation de l'ensemble.

Ne pas déployer cette branche en production tant que la phase 09 n'est pas achevée. Utiliser uniquement des données fictives pour la recette.
