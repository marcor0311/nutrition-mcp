from typing import Annotated, Literal, NotRequired, TypedDict

from pydantic import BaseModel, ConfigDict, Field, model_validator


class LabelPhoto(TypedDict):
    download_url: str
    file_id: str
    mime_type: NotRequired[str]
    file_name: NotRequired[str]


MassUnit = Literal["g", "ml"]
RequestUnit = Literal["g", "ml", "serving"]
PositiveAmount = Annotated[float, Field(gt=0, allow_inf_nan=False)]
NonnegativeAmount = Annotated[float, Field(ge=0, allow_inf_nan=False)]
LabelText = Annotated[str, Field(min_length=1, max_length=300)]
NutrientCode = Literal[
    "energy", "total_fat", "saturated_fat", "trans_fat", "monounsaturated_fat",
    "polyunsaturated_fat", "cholesterol", "carbohydrates", "fiber",
    "total_sugars", "added_sugars", "protein", "sodium", "other",
]


class LabelModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NutrientReading(LabelModel):
    code: NutrientCode
    other_name: LabelText | None = Field(None, description="Nombre impreso para un nutriente other.")
    amount: NonnegativeAmount | None = None
    unit: Literal["kcal", "kJ", "g", "mg", "µg", "IU"] | None = None
    qualifier: Literal["=", "<", "<=", "~"] = "="
    daily_value_percent: NonnegativeAmount | None = Field(None, description="%VD o %VRN impreso.")

    @model_validator(mode="after")
    def validate_reading(self) -> "NutrientReading":
        if (self.amount is None) != (self.unit is None):
            raise ValueError("La cantidad y la unidad del nutriente van juntas")
        if self.amount is None and self.daily_value_percent is None:
            raise ValueError("Indica una cantidad o un porcentaje visible")
        if self.amount is None and self.qualifier != "=":
            raise ValueError("El calificador requiere una cantidad")
        if (self.code == "other") != (self.other_name is not None):
            raise ValueError("other_name se requiere solo para un nutriente other")
        if self.unit and ((self.code == "energy") != (self.unit in {"kcal", "kJ"})):
            raise ValueError("Usa kcal o kJ para energía")
        return self


class NutritionPanel(LabelModel):
    basis: Literal["per_serving", "per_100_g", "per_100_ml"]
    preparation: LabelText | None = Field(None, description="Estado impreso, por ejemplo escurrido o preparado.")
    nutrients: Annotated[list[NutrientReading], Field(min_length=1, max_length=50)]

    @model_validator(mode="after")
    def validate_nutrients(self) -> "NutritionPanel":
        seen = set()
        for nutrient in self.nutrients:
            name = (nutrient.other_name or nutrient.code).casefold()
            key = (name, nutrient.unit if nutrient.code == "energy" else None)
            if key in seen:
                raise ValueError("Cada nutriente se transcribe una vez por columna")
            seen.add(key)
        return self


class ProductIdentity(LabelModel):
    """Identidad del producto seleccionado por la persona."""

    name: LabelText = Field(description="Nombre del producto indicado explícitamente por la persona.")
    brand: LabelText | None = None
    presentation: LabelText | None = None
    barcode: Annotated[str, Field(pattern=r"^([0-9]{8}|[0-9]{12,14})$")] | None = None
    net_amount: PositiveAmount | None = None
    net_unit: MassUnit | None = None
    portion_group_id: Literal[
        "fruta", "vegetales", "carbohidrato", "proteina_magra",
        "proteina_media", "grasa", "frutos_secos", "lacteo",
    ] | None = Field(None, description="Clasificación en el banco de porciones, si se conoce.")

    @model_validator(mode="after")
    def validate_identity(self) -> "ProductIdentity":
        if (self.net_amount is None) != (self.net_unit is None):
            raise ValueError("El contenido neto requiere cantidad y unidad")
        return self


class ProductLabel(ProductIdentity):
    """Identidad indicada por la persona y datos visibles de la etiqueta."""

    serving_amount: PositiveAmount | None = None
    serving_unit: MassUnit | None = None
    serving_description: LabelText | None = Field(None, description="Medida o descripción impresa de la porción.")
    servings_per_package: PositiveAmount | None = None
    servings_per_package_approximate: bool = False
    daily_value_reference: LabelText | None = None
    unreadable_fields: Annotated[list[LabelText], Field(max_length=30)] = Field(default_factory=list)
    panels: Annotated[list[NutritionPanel], Field(min_length=1, max_length=6)]

    @model_validator(mode="after")
    def validate_label(self) -> "ProductLabel":
        if (self.serving_amount is None) != (self.serving_unit is None):
            raise ValueError("El tamaño de porción requiere cantidad y unidad")
        if self.servings_per_package_approximate and self.servings_per_package is None:
            raise ValueError("Indica el número aproximado de porciones impreso")
        if len({(panel.basis, (panel.preparation or "").casefold()) for panel in self.panels}) != len(self.panels):
            raise ValueError("Usa un panel por base y preparación impresa")
        return self
