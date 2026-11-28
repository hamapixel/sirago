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

## 09C — Agents et affectations (candidat de développement)

- Matricule stable calculé à partir de la clé primaire, fiche professionnelle, date de recrutement, dernière connexion et attestation nominative du responsable. Cette attestation n'est pas une vérification indépendante de la pièce d'identité.
- Pour les nouveaux agents, gare obligatoire sélectionnée parmi les points de départ des trajets actifs de leur propre compagnie. Les agents historiques doivent compléter leur fiche. Jusqu'à régularisation, les agents historiques sans affectation conservent leur périmètre compagnie : il faudra supprimer cette exception avant production.
- Filtrage serveur des départs, réservations et détails, manifestes JSON/PDF, recherche/validation QR et historique de contrôle selon ville et gare de départ. Les rôles et l'isolation des compagnies restent en vigueur.
- Les gares sont actuellement identifiées par le couple exact ville / point de départ des trajets existants, pas encore par un référentiel de gares à identifiant stable ; harmoniser les libellés avant production.
- Superadmin MFA : consultation des fiches agents depuis la fiche compagnie, notification générique lors de la création. Ces contrôles sont complétés par 09F.
- Migration 0014 additive ; aucune suppression de compte existant.

## 09D — Création assistée et activation (candidat de développement)

- Superadmin MFA : création de voyageurs et de compagnies avec dossier textuel complet. Compte utilisateur initialement inactif et sans mot de passe utilisable.
- Invitation aléatoire de 256 bits, empreinte SHA-256 en base, expiration de 24 heures, usage unique avec verrou transactionnel. Réémission motivée pour les comptes invités non activés, invalidation de l'ancien code.
- Code affiché uniquement dans la réponse de création ou de réémission, jamais dans l'URL ni dans l'historique administratif. Transmission manuelle par le Superadmin après vérification du destinataire ; aucun envoi SMS, WhatsApp ou email automatique ni vérification OTP n'est encore raccordé.
- Le titulaire saisit le code depuis la page de connexion, accepte les conditions de test et définit son mot de passe. Activation du compte puis connexion normale ; la compagnie reste PENDING jusqu'à l'approbation documentaire.
- Contrôles serveur : CSRF, MFA, limitation de débit, unicité des coordonnées, validation du dossier et du mot de passe, journal administratif sans secret. Réactivation manuelle du voyageur bloquée tant que l'invitation n'est pas consommée.
- Migration additive 0015. Avant production : définir une procédure de remise sécurisée du code, les conditions d'utilisation définitives et les modalités de vérification des contacts.

## 09E — MFA des responsables (candidat de développement)

- Réutilisation du TOTP existant (secret chiffré, code à six chiffres, protection anti-rejeu, huit codes de secours hachés et consommables une seule fois).
- Superadmin et responsable compagnie : MFA obligatoire en production. En développement, activer `SIRAGO_COMPANY_MFA_REQUIRED=1` dans .env puis recréer le backend pour tester manuellement. Garder ce paramètre à 0 pour la suite de tests historiques ; les tests MFA dédiés l'activent eux-mêmes.
- Aucun accès authentifié avant le second facteur, y compris à l'inscription directe. Les voyageurs et agents conservent leur connexion habituelle. Les propriétaires historiques devront activer le MFA.
- Le Superadmin déjà authentifié par MFA émet un code privé de 15 minutes après contrôle du titulaire ; remise manuelle hors bande. Réinitialisation explicite et motivée : révocation des sessions et anciens codes, journalisation, nouvelle association TOTP.
- L'activation MFA ne vaut pas validation KYB. Les responsables PENDING doivent toujours soumettre le dossier et les pièces.
- Pas de migration additionnelle ; réutilisation des tables MFA existantes. Conserver la clé Django de façon sécurisée, utiliser Redis partagé, HTTPS, horloge synchronisée et vérifier la procédure de récupération avant production.

## 09F — Contrôle administratif des agents (candidat de développement)

- Nouveaux agents en attente dès la création ; aucun accès avant validation indépendante. Le responsable dépose le recto et le verso de la pièce d'identité dans sa fiche. Scans JPEG/PNG limités à 2 Mio, normalisés et chiffrés avec le même service KYB, mais avec un contexte cryptographique distinct par agent et type de document.
- Le Superadmin MFA consulte les pièces privées, atteste leur examen et motive sa décision. Contrôle de la gare active et de la fiche complète, révision obligatoire, journalisation des dépôts, consultations, validations, suspensions et changements de compte. Aucun secret dans le journal.
- Une suspension administrative ne peut pas être levée par le responsable, même par changement de rôle, de fiche ou de mot de passe. Le Superadmin peut rouvrir un dossier pour corrections (accès toujours bloqué), ou le valider après examen. Les changements de rôle, de fiche ou de justificatif imposent un réexamen ; sessions révoquées et abonnements push supprimés.
- Les anciens agents LEGACY sont bloqués en production. Pour la recette stricte locale, activer `SIRAGO_AGENT_REVIEW_REQUIRED=1` dans .env puis recréer le backend. Le mode local historique reste disponible pour les anciens tests ; les nouveaux agents PENDING sont bloqués même en mode local. Les tests dédiés activent eux-mêmes le contrôle strict.
- Migration additive 0016. Régulariser les anciennes compagnies déjà validées avant lancement ; leur statut historique n'est pas automatiquement modifié. Le contrôle documentaire reste humain, sans interrogation d'un registre officiel. La rétention, la gestion des clés et la vérification juridique des justificatifs restent des prérequis de production.

## 09G — Durcissement et recette (candidat)

- Un dossier KYB VERIFIED peut être rouvert pour correction uniquement par le Superadmin MFA, avec motif et révision. L'identité publique précédemment approuvée reste en place jusqu'à la nouvelle approbation ; si un risque exige l'arrêt de l'activité, utiliser la suspension administrative selon les règles de réservation existantes.
- Tests de configuration : impossibilité de désactiver les trois contrôles d'accès en production et refus du stockage documentaire sans clé valide.
- Commande en lecture seule `python manage.py check_identity_readiness` : vérifie le profil de production, les trois protections, la clé documentaire dédiée, la régularisation des compagnies actives et de leurs agents actifs, le MFA des responsables et le déchiffrement de chaque justificatif. Code de sortie non nul en cas de problème. Aucun secret ni identifiant de personne affiché. À lancer sur le serveur de préproduction avec les variables réelles, avant ouverture commerciale.
- La commande n'est pas un audit externe ni une preuve de conformité. La recette manuelle des écrans, TLS, sauvegarde et restauration chiffrées, conservation des documents, antivirus, clés, OTP, conditions légales, paiements réels et tests de charge restent des conditions de lancement.

## Étape restante
09H : fusion après validation de l'ensemble.

Ne pas déployer cette branche en production tant que la phase 09 n'est pas achevée. Utiliser uniquement des données fictives pour la recette.
