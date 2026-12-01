# MTG Gather — tableau de bord

Application locale de suivi de parties MTG Arena (Django + SQLite + Bulma 1.0.4, thème sombre).
Public : un joueur débutant qui veut voir vite son taux de victoire et ses dernières parties.

Contenu réel à afficher :
- Titre "Tableau de bord", sous-titre "Standard · 4 parties enregistrées"
- 4 métriques : Taux de victoire 75% (3 V · 1 D), Parties jouées 4, Série actuelle 3 victoires, Durée moyenne 6,8 tours, victoire la plus rapide tour 4
- Tableau "Dernières parties" : Résultat (Victoire/Défaite), Deck (Mono-Rouge), Tours, Vie, lien "ouvrir"
- Bloc "Par deck" avec barre de progression 3/4

Contraintes : thème sombre (fond #0b0e14, surfaces #121722, accent violet #7b61ff, orange #ff8a3d, vert #2fd98b, rouge #ff5470), aucune image, aucun JavaScript, typographie système, français.
Ce qui manque : logo, illustrations — à ne pas inventer.
