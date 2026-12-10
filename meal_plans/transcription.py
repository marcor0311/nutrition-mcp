from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from meal_plans.catalog import DailyEnergyTarget, DocumentText, ExtractionIssue, MealTarget, PageNumber, PositiveKcal


class PlanTranscription(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    objective: DocumentText | None = None
    objective_kcal_range: tuple[PositiveKcal, PositiveKcal] | None = Field(
        None, description="Rango diario de ingreso explícito. Si el PDF da una cifra única, repítela."
    )
    daily_requirement_text: DocumentText | None = None
    goal_source_page: PageNumber | None = None
    daily_energy_targets: tuple[DailyEnergyTarget, ...] = Field(
        (), description="Ingresos diarios según el tipo de día, con sus gastos si aparecen."
    )
    meals: Annotated[tuple[MealTarget, ...], Field(min_length=1, max_length=30)]
    issues: tuple[ExtractionIssue, ...] = Field(
        (), description="Datos ambiguos o ilegibles; meal_position comienza en 1."
    )

    @model_validator(mode="after")
    def validate_transcription(self) -> "PlanTranscription":
        if self.objective_kcal_range and self.objective_kcal_range[0] > self.objective_kcal_range[1]:
            raise ValueError("El mínimo diario debe ser menor o igual al máximo")
        if (self.objective or self.objective_kcal_range or self.daily_requirement_text) and not self.goal_source_page:
            raise ValueError("Indica la página del objetivo diario")
        if any(issue.meal_position and issue.meal_position > len(self.meals) for issue in self.issues):
            raise ValueError("Hay una duda asociada a un tiempo de comida inexistente")
        for position, meal in enumerate(self.meals, 1):
            if (meal.time is None) != (meal.time_source_page is None):
                raise ValueError(f"Indica la hora y su página juntas en la comida {position}")
            if meal.end_time is not None and (meal.time is None or meal.end_time <= meal.time):
                raise ValueError(f"El fin del rango debe ser posterior al inicio en la comida {position}")
            if (meal.declared_kcal is None) != (meal.declared_kcal_source_page is None):
                raise ValueError(f"Indica las kcal declaradas y su página juntas en la comida {position}")
            if len({p.group_id for p in meal.portions}) != len(meal.portions):
                raise ValueError(f"Indica una sola cantidad por grupo en la comida {position}")
        return self
