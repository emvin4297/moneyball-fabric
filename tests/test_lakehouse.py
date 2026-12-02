"""NullType / all-null object handling for Fabric Spark Arrow conversion."""

from __future__ import annotations

from types import SimpleNamespace

import pandas as pd

from moneyball_fabric import lakehouse as lh


class _NullType:
    def simpleString(self) -> str:
        return "void"


class _StringType:
    def simpleString(self) -> str:
        return "string"


class _DoubleType:
    def simpleString(self) -> str:
        return "double"


class _Field:
    def __init__(self, name: str, data_type: object) -> None:
        self.name = name
        self.dataType = data_type


class _Schema:
    def __init__(self, fields: list[_Field]) -> None:
        self.fields = fields


class _FakeSDF:
    def __init__(self, frame: pd.DataFrame, schema: _Schema) -> None:
        self._frame = frame
        self.schema = schema
        self.cast_columns: list[str] = []

    def withColumn(self, name: str, _expr: object) -> _FakeSDF:
        fields = [
            _Field(field.name, _StringType() if field.name == name else field.dataType)
            for field in self.schema.fields
        ]
        out = _FakeSDF(self._frame, _Schema(fields))
        out.cast_columns = [*self.cast_columns, name]
        return out

    def toPandas(self) -> pd.DataFrame:
        if lh.nulltype_field_names(self.schema):
            raise RuntimeError(
                "SparkException: [INTERNAL_ERROR_ATTRIBUTE_NOT_FOUND] "
                "Could not find void column in Arrow conversion"
            )
        return self._frame


class _Conf:
    def set(self, *_args: object, **_kwargs: object) -> None:
        return None


class _Writer:
    def __init__(self, captured: dict) -> None:
        self._captured = captured

    def format(self, *_args: object, **_kwargs: object) -> _Writer:
        return self

    def mode(self, *_args: object, **_kwargs: object) -> _Writer:
        return self

    def option(self, *_args: object, **_kwargs: object) -> _Writer:
        return self

    def saveAsTable(self, name: str) -> None:
        self._captured["table"] = name


class _WriteSDF:
    def __init__(self, frame: pd.DataFrame, captured: dict) -> None:
        self.frame = frame
        self._captured = captured
        fields = []
        for col, series in frame.items():
            data_type: object
            if pd.api.types.is_numeric_dtype(series):
                data_type = _DoubleType()
            elif str(series.dtype) in {"object", "string"} and series.isna().all():
                data_type = _NullType()
            else:
                data_type = _StringType()
            fields.append(_Field(col, data_type))
        self.schema = _Schema(fields)

    @property
    def write(self) -> _Writer:
        return _Writer(self._captured)

    def withColumn(self, name: str, _expr: object) -> _WriteSDF:
        fields = [
            _Field(field.name, _StringType() if field.name == name else field.dataType)
            for field in self.schema.fields
        ]
        out = _WriteSDF(self.frame, self._captured)
        out.schema = _Schema(fields)
        return out


class _Spark:
    def __init__(self, captured: dict) -> None:
        self.conf = _Conf()
        self._captured = captured

    def createDataFrame(self, frame: pd.DataFrame) -> _WriteSDF:
        self._captured["frame"] = frame
        return _WriteSDF(frame, self._captured)


def test_pandas_frame_for_spark_casts_all_null_object_columns():
    frame = pd.DataFrame(
        {
            "club_id": [11, 27],
            "total_market_value": [None, None],
            "coach_name": [None, None],
        }
    )
    assert frame["total_market_value"].dtype == object
    assert frame["coach_name"].dtype == object

    out = lh.pandas_frame_for_spark(frame)
    assert str(out["total_market_value"].dtype) == "float64"
    assert str(out["coach_name"].dtype) == "string"
    assert out["total_market_value"].isna().all()
    assert out["coach_name"].isna().all()


def test_is_spark_nulltype_detects_void_and_null():
    assert lh.is_spark_nulltype(_NullType())
    assert lh.is_spark_nulltype(SimpleNamespace(simpleString=lambda: "null"))
    assert not lh.is_spark_nulltype(_StringType())
    assert not lh.is_spark_nulltype(_DoubleType())


def test_cast_spark_nulltypes_to_string_without_pyspark(monkeypatch):
    monkeypatch.setattr(lh, "_lit_null_string", lambda col: f"string:{col}")
    frame = pd.DataFrame({"club_id": [11], "total_market_value": [None]})
    sdf = _FakeSDF(
        frame,
        _Schema([_Field("club_id", _DoubleType()), _Field("total_market_value", _NullType())]),
    )
    out = lh.cast_spark_nulltypes_to_string(sdf)
    assert out.cast_columns == ["total_market_value"]
    assert lh.nulltype_field_names(out.schema) == []
    converted = out.toPandas()
    assert list(converted.columns) == ["club_id", "total_market_value"]


def test_read_spark_table_as_pandas_casts_void_before_arrow(monkeypatch):
    monkeypatch.setattr(lh, "_lit_null_string", lambda col: f"string:{col}")
    frame = pd.DataFrame({"club_id": [11], "total_market_value": [None]})
    sdf = _FakeSDF(
        frame,
        _Schema([_Field("club_id", _DoubleType()), _Field("total_market_value", _NullType())]),
    )
    spark = SimpleNamespace(table=lambda _name: sdf)
    out = lh.read_spark_table_as_pandas(spark, "silver_clubs")
    assert out.equals(frame)


def test_write_delta_table_sanitizes_all_null_object_columns(monkeypatch):
    monkeypatch.setattr(lh, "_lit_null_string", lambda col: f"string:{col}")
    captured: dict = {}
    frame = pd.DataFrame(
        {
            "club_id": [11, 27],
            "total_market_value": [None, None],
            "coach_name": [None, None],
        }
    )
    path = lh.write_delta_table(frame, "silver_clubs", spark=_Spark(captured))
    assert path == "table:silver_clubs"
    written = captured["frame"]
    assert str(written["total_market_value"].dtype) == "float64"
    assert str(written["coach_name"].dtype) == "string"
    assert captured["table"] == "silver_clubs"


def test_align_frame_to_columns_adds_typed_nulls_not_zero():
    frame = pd.DataFrame({"model_name": ["xgboost"]})
    out = lh.align_frame_to_columns(
        frame,
        {"paid_transfer_mae_eur": "double", "paid_transfer_n": "bigint", "status": "string"},
    )
    assert pd.isna(out.loc[0, "paid_transfer_mae_eur"])
    assert pd.isna(out.loc[0, "paid_transfer_n"])
    assert pd.isna(out.loc[0, "status"])
    assert out.loc[0, "paid_transfer_mae_eur"] != 0
