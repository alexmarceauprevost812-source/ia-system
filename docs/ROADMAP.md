# Feuille de route

Cette feuille de route décrit des jalons techniques, pas des dates promises.

## 0.1 — Agent système minimal

- [x] Ollama comme fournisseur d’IA par défaut.
- [x] Protocole JSON entre l’IA et le système.
- [x] Courtier d’actions avec permissions limitées.
- [x] Simulation par défaut des ouvertures d’applications.
- [x] Tests unitaires automatisés.
- [ ] Intégration continue GitHub Actions.
- [ ] Documentation d’installation vérifiée sur plusieurs distributions Linux.

## 0.2 — Interface de démonstration

- [ ] Fenêtre principale noire et orange.
- [ ] Conversation IA locale en temps réel.
- [ ] Affichage des actions proposées avant autorisation.
- [ ] Centre de notifications et réglages de confidentialité.
- [ ] Journal consultable des actions.

## 0.3 — Services et sécurité

- [ ] Service système séparé de l’interface.
- [ ] Permissions par application et par action.
- [ ] Confirmation obligatoire pour les opérations sensibles.
- [ ] Stockage chiffré de la configuration.
- [ ] Tests d’intrusion sur le protocole d’actions.

## 0.4 — Image Linux démarrable

- [ ] Construction reproductible d’une image pour machine virtuelle.
- [ ] Démarrage automatique de l’interface ios-ia.
- [ ] Gestion des mises à jour et retour arrière.
- [ ] Documentation matérielle.

## Ensuite

- Installation sur un ordinateur de test dédié.
- Adaptation progressive à des périphériques précis.
- Étude d’une version mobile uniquement avec des pilotes maintenus.

## Critère de réussite du premier jalon public

Un utilisateur doit pouvoir démarrer une image de démonstration, discuter avec une IA locale et autoriser explicitement une action réelle, sans connexion obligatoire à un service cloud.
