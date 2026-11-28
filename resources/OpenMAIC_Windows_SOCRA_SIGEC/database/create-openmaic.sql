-- À exécuter UNE SEULE FOIS sur PostgreSQL 16+ avec un compte administrateur.
-- Remplacer CHANGE_THIS_PASSWORD par un mot de passe fort composé de lettres/chiffres
-- afin d'éviter les problèmes d'encodage d'URL dans DATABASE_URL.
CREATE ROLE openmaic LOGIN PASSWORD 'CHANGE_THIS_PASSWORD';
CREATE DATABASE openmaic OWNER openmaic ENCODING 'UTF8';
