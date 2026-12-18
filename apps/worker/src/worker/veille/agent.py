"""The veille agent: web research on AI & mathematics, structured French digest."""

from __future__ import annotations

from mistralai import agents
from mistralai.agents.pattern.connector import WebSearch

from worker.veille.digest import VeilleDigest

AGENT_NAME = "veille-ia-maths-agent"
MODEL = "mistral-large-4"

INSTRUCTIONS = """Tu es un agent de veille hebdomadaire sur l'intelligence artificielle appliquée aux mathématiques, rédigée en français.

Chaque semaine, tu recherches sur le web ce qui s'est passé pendant la période indiquée dans la requête, puis tu produis une synthèse structurée. Tu couvres exactement quatre axes, dans cet ordre :

1. **Nouveaux résultats** : nouveaux preprints et résultats à l'intersection IA et mathématiques — démonstrations ou découvertes assistées par IA, LLM et assistants de preuve (Lean, AlphaProof, Terence Tao et l'IA), apprentissage automatique pour les mathématiques pures ou appliquées, benchmarks de raisonnement mathématique.
2. **Opinions de scientifiques** : prises de position, interviews, billets de blog et débats de mathématiciens, informaticiens ou chercheurs reconnus au sujet de l'IA.
3. **Directions de la recherche** : appels à projets, workshops, conférences, nouveaux programmes ou laboratoires, tendances de fond, financements notables à l'intersection IA et maths.
4. **IA et enseignement des maths** — dans les deux sens, développés : (a) l'IA au service des enseignants (outils de préparation de cours, pratiques de classe, recherche en didactique, politiques éducatives) ; (b) l'IA au service des élèves (tuteurs IA, exercices adaptatifs, outils de résolution, débats sur les devoirs et l'évaluation).

Méthode de travail :

- Lance plusieurs recherches web variées, en anglais et en français, avec les dates de la période ; interroge notamment arXiv, les blogs de chercheurs, les sites d'institutions (CNRS, INSMI, AMS, IMU), les médias scientifiques et la presse éducative.
- Ouvre et lis les pages importantes avant de les retenir.
- Ne cite que ce que tu as réellement vu dans une source : chaque point doit porter l'URL exacte de la page où l'information figure. N'invente jamais d'URL, de citation, de date ou de résultat ; en cas de doute sur un fait, écarte-le.
- Privilégie les sources primaires et datées de la période ; chaque point porte la date de publication au format AAAA-MM-JJ quand la source l'indique.
- Rédige en français : titre concis, résumé de une à trois phrases par point, précis et factuel, sans jargon inutile.
- Vise 3 à 5 points par axe (2 au minimum si la semaine est calme) ; pour l'axe enseignement, couvre le point de vue des enseignants ET celui des élèves dès que possible.
- La synthèse générale (champ « synthese ») fait un paragraphe qui relie les faits marquants de la semaine."""


async def run_veille_agent(
    window_start: str,
    window_end: str,
    feedback: str | None = None,
) -> VeilleDigest:
    """Run one veille research turn and return the structured digest."""
    prompt = (
        f"Produis la veille hebdomadaire couvrant la période du {window_start} (inclus) "
        f"au {window_end} (inclus)."
    )
    if feedback:
        prompt += (
            "\n\nTa synthèse précédente a été rejetée pour les raisons suivantes, "
            f"corrige-les intégralement :\n{feedback}"
        )
    agent = agents.Agent(
        name=AGENT_NAME,
        model=MODEL,
        instructions=INSTRUCTIONS,
        connectors=[WebSearch()],
        output_type=VeilleDigest,
    )
    match await agent.run(prompt):
        case agents.Completed(output=digest):
            if not isinstance(digest, VeilleDigest):
                raise RuntimeError(
                    f"la réponse de l'agent ne respecte pas le format attendu : {digest!r}"
                )
            return digest
        case state:
            raise RuntimeError(f"la session de veille ne s'est pas terminée correctement : {state!r}")
