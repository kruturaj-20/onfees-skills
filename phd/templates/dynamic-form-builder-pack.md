# Template Pack F — Complete 7-Table Dynamic Form Builder, Deep Clone, 3-Mode Fee Gate & React Field Renderer

Drop these backend models, deep-clone service, dynamic validator, and React components into any new ERP to get a full **No-Code Form Builder + Multi-Step Applicant Wizard** out of the box.

---

## 1. Complete 7-Table SQLAlchemy Models (`backend/app/models/form_builder.py`)

```python
import uuid
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from app.core.database import Base
from app.models.base import AuditMixin


class AdmissionFormConfig(Base, AuditMixin):
    __tablename__ = "admission_form_configs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    institute_id = Column(UUID(as_uuid=True), ForeignKey("institutes.id", ondelete="CASCADE"), nullable=False, index=True)
    phd_batch_year = Column(String(50), nullable=False)  # e.g. '2026-2027'
    form_title = Column(String(255), nullable=False)
    button_label = Column(String(100), default="Apply Now", nullable=False)
    badge_tag = Column(String(100), default="Standard Pathway", nullable=True)
    registration_start_date = Column(DateTime(timezone=True), nullable=True)
    registration_end_date = Column(DateTime(timezone=True), nullable=True)
    is_registration_open = Column(Boolean, default=True, nullable=False)
    declaration_text = Column(Text, nullable=False, default="I declare all particulars furnished are true and complete.")
    show_candidate_photo = Column(Boolean, default=True, nullable=False)
    show_candidate_signature = Column(Boolean, default=True, nullable=False)
    validate_phone_strict = Column(Boolean, default=True, nullable=False)
    validate_email_strict = Column(Boolean, default=True, nullable=False)
    pdf_template_theme = Column(String(50), default="MODERN", nullable=False)  # MODERN | CLASSIC | MINIMAL | HERITAGE

    # 3-Mode Application Fee & Bank Routing
    has_application_fee = Column(Boolean, default=False, nullable=False)
    fee_name = Column(String(255), default="Application Form Fees", nullable=True)
    fee_head_id = Column(UUID(as_uuid=True), ForeignKey("fee_heads.id", ondelete="SET NULL"), nullable=True)
    bank_account_id = Column(UUID(as_uuid=True), ForeignKey("institute_bank_accounts.id", ondelete="SET NULL"), nullable=True)
    bank_mapping_status = Column(String(30), default="APPROVED", nullable=False)  # NONE | PENDING | APPROVED | REJECTED
    bank_mapping_remarks = Column(Text, nullable=True)
    fee_amount = Column(Numeric(12, 2), default=0.00, nullable=True)
    fee_collection_point = Column(String(50), default="BEFORE_SUBMIT", nullable=False)  # BEFORE_FILL | BEFORE_SUBMIT | BEFORE_SCRUTINY
    fee_settings_version = Column(Integer, default=1, nullable=False)
    is_legacy_fee_flow = Column(Boolean, default=False, nullable=False)
    display_order = Column(Integer, default=1, nullable=False)


class AdmissionRouteConfig(Base, AuditMixin):
    __tablename__ = "admission_route_configs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    institute_id = Column(UUID(as_uuid=True), ForeignKey("institutes.id", ondelete="CASCADE"), nullable=False, index=True)
    form_config_id = Column(UUID(as_uuid=True), ForeignKey("admission_form_configs.id", ondelete="CASCADE"), nullable=False, index=True)
    route_code = Column(String(50), nullable=False)  # 'PET' | 'EXEMPTION' | 'DIRECT' | custom
    route_title = Column(String(255), nullable=False)
    badge_label = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    pathway_behavior = Column(String(30), default="PET", nullable=False)  # PET | EXEMPTION | DIRECT
    open_fee_amount = Column(Numeric(12, 2), nullable=True, default=1500.00)
    reserved_fee_amount = Column(Numeric(12, 2), nullable=True, default=1000.00)
    fee_display_text = Column(String(255), nullable=True)
    accent_theme = Column(String(30), default="indigo", nullable=False)
    is_enabled = Column(Boolean, default=True, nullable=False)
    is_system_default = Column(Boolean, default=False, nullable=False)
    display_order = Column(Integer, default=1, nullable=False)


class AdmissionFormSection(Base, AuditMixin):
    __tablename__ = "admission_form_sections"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    form_config_id = Column(UUID(as_uuid=True), ForeignKey("admission_form_configs.id", ondelete="CASCADE"), nullable=False)
    section_code = Column(String(50), nullable=False)  # PERSONAL, CONTACT, EDUCATION, EMPLOYMENT, RESEARCH, DOCUMENTS
    section_title = Column(String(100), nullable=False)
    is_enabled = Column(Boolean, default=True, nullable=False)
    display_order = Column(Integer, default=1, nullable=False)


class CustomFormField(Base, AuditMixin):
    __tablename__ = "custom_form_fields"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    form_config_id = Column(UUID(as_uuid=True), ForeignKey("admission_form_configs.id", ondelete="CASCADE"), nullable=False)
    section_id = Column(UUID(as_uuid=True), ForeignKey("admission_form_sections.id", ondelete="CASCADE"), nullable=False)
    field_code = Column(String(100), nullable=False)
    field_label = Column(String(255), nullable=False)
    field_type = Column(String(50), nullable=False)  # TEXT | NUMBER | DROPDOWN | RADIO | CHECKBOX | DATE | FILE_UPLOAD | EMAIL
    options_json = Column(JSONB, nullable=True)
    is_required = Column(Boolean, default=False, nullable=False)
    is_enabled = Column(Boolean, default=True, nullable=False)
    display_order = Column(Integer, default=1, nullable=False)
    placeholder = Column(String(255), nullable=True)
    helper_text = Column(String(500), nullable=True)
    min_length = Column(Integer, nullable=True)
    max_length = Column(Integer, nullable=True)
    min_value = Column(Float, nullable=True)
    max_value = Column(Float, nullable=True)
    regex_pattern = Column(String(255), nullable=True)


class EducationCourseConfig(Base, AuditMixin):
    __tablename__ = "education_course_configs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    form_config_id = Column(UUID(as_uuid=True), ForeignKey("admission_form_configs.id", ondelete="CASCADE"), nullable=False)
    course_level = Column(String(50), nullable=False)  # 10TH, 12TH, DIPLOMA, UG, PG, OTHER
    course_name = Column(String(100), nullable=False)
    grading_type = Column(String(50), default="MARKS_OBTAINED_TOTAL", nullable=False)
    show_obtained_marks = Column(Boolean, default=True, nullable=False)
    show_out_of_marks = Column(Boolean, default=True, nullable=False)
    show_cgpa = Column(Boolean, default=True, nullable=False)
    show_sgpa = Column(Boolean, default=False, nullable=False)
    show_percentage = Column(Boolean, default=True, nullable=False)
    show_class_division = Column(Boolean, default=True, nullable=False)
    show_rank = Column(Boolean, default=False, nullable=False)
    is_required = Column(Boolean, default=True, nullable=False)
    is_enabled = Column(Boolean, default=True, nullable=False)
    display_order = Column(Integer, default=1, nullable=False)


class CategoryMasterConfig(Base, AuditMixin):
    __tablename__ = "category_master_configs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    form_config_id = Column(UUID(as_uuid=True), ForeignKey("admission_form_configs.id", ondelete="CASCADE"), nullable=False)
    category_code = Column(String(50), nullable=False)
    category_name = Column(String(100), nullable=False)
    is_fee_exempted = Column(Boolean, default=False, nullable=False)
    is_required_doc = Column(Boolean, default=False, nullable=False)
    is_enabled = Column(Boolean, default=True, nullable=False)
    display_order = Column(Integer, default=1, nullable=False)


class DocumentMasterConfig(Base, AuditMixin):
    __tablename__ = "document_master_configs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    form_config_id = Column(UUID(as_uuid=True), ForeignKey("admission_form_configs.id", ondelete="CASCADE"), nullable=False)
    doc_code = Column(String(50), nullable=False)
    doc_name = Column(String(255), nullable=False)
    is_required = Column(Boolean, default=True, nullable=False)
    max_size_mb = Column(Integer, default=5, nullable=False)
    allowed_formats = Column(String(100), default="PDF,JPG,PNG", nullable=False)
    is_enabled = Column(Boolean, default=True, nullable=False)
    display_order = Column(Integer, default=1, nullable=False)
```

---

## 2. Transactional Deep-Clone Recipe (`clone_form_config`)

> **Critical Detail:** When cloning `CustomFormField` rows, you MUST map each old `section.id` to its newly created `section.id` (`section_id_map[old_sec.id] = new_sec.id`) so custom fields stay attached to the cloned form's sections rather than pointing back to the source form!

```python
async def deep_clone_form_config(
    db: AsyncSession,
    source: AdmissionFormConfig,
    *,
    batch_year: str,
    form_title: str,
    button_label: str,
    badge_tag: str | None,
    copy_fee: bool = True,
    open_immediately: bool = False,
) -> AdmissionFormConfig:
    cloned = AdmissionFormConfig(
        institute_id=source.institute_id,
        phd_batch_year=batch_year,
        form_title=form_title,
        button_label=button_label,
        badge_tag=badge_tag,
        is_registration_open=open_immediately,
        declaration_text=source.declaration_text,
        show_candidate_photo=source.show_candidate_photo,
        show_candidate_signature=source.show_candidate_signature,
        validate_phone_strict=source.validate_phone_strict,
        validate_email_strict=source.validate_email_strict,
        pdf_template_theme=source.pdf_template_theme,
        has_application_fee=source.has_application_fee if copy_fee else False,
        fee_name=source.fee_name if copy_fee else "Application Form Fees",
        fee_head_id=source.fee_head_id if copy_fee else None,
        bank_account_id=source.bank_account_id if copy_fee else None,
        bank_mapping_status=source.bank_mapping_status if copy_fee else "APPROVED",
        fee_amount=source.fee_amount if copy_fee else 0,
        fee_collection_point=source.fee_collection_point if copy_fee else "BEFORE_SUBMIT",
    )
    db.add(cloned)
    await db.flush()

    # 1. Clone Sections & record old_id -> new_id map
    section_id_map: dict[uuid.UUID, uuid.UUID] = {}
    old_sections = (
        await db.execute(
            select(AdmissionFormSection).where(
                AdmissionFormSection.form_config_id == source.id,
                AdmissionFormSection.is_deleted == False,
            )
        )
    ).scalars().all()
    for sec in old_sections:
        new_sec = AdmissionFormSection(
            form_config_id=cloned.id,
            section_code=sec.section_code,
            section_title=sec.section_title,
            is_enabled=sec.is_enabled,
            display_order=sec.display_order,
        )
        db.add(new_sec)
        await db.flush()
        section_id_map[sec.id] = new_sec.id

    # 2. Clone Custom Fields using remapped section_id
    old_fields = (
        await db.execute(
            select(CustomFormField).where(
                CustomFormField.form_config_id == source.id,
                CustomFormField.is_deleted == False,
            )
        )
    ).scalars().all()
    for f in old_fields:
        mapped_sec_id = section_id_map.get(f.section_id)
        if not mapped_sec_id:
            continue
        db.add(
            CustomFormField(
                form_config_id=cloned.id,
                section_id=mapped_sec_id,
                field_code=f.field_code,
                field_label=f.field_label,
                field_type=f.field_type,
                options_json=f.options_json,
                is_required=f.is_required,
                is_enabled=f.is_enabled,
                display_order=f.display_order,
                placeholder=f.placeholder,
                helper_text=f.helper_text,
                min_length=f.min_length,
                max_length=f.max_length,
                min_value=f.min_value,
                max_value=f.max_value,
                regex_pattern=f.regex_pattern,
            )
        )

    # 3. Clone Courses, Categories, Documents, and Admission Routes (same pattern)
    await db.flush()
    return cloned
```

---

## 3. Server & Client Dynamic `CustomFormField` Validator

Always validate `custom_responses_json` on **both** Final Submit in React and `POST /api/admissions/submit` in FastAPI so API callers cannot bypass required custom fields:

```python
import re
from typing import Any


def validate_custom_field_responses(
    fields: list[CustomFormField],
    responses: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    for f in fields:
        if not f.is_enabled:
            continue
        val = responses.get(f.field_code)
        is_empty = val is None or (isinstance(val, str) and not val.strip()) or (isinstance(val, list) and len(val) == 0)
        if f.is_required and is_empty:
            errors.append(f"{f.field_label} is required.")
            continue
        if is_empty:
            continue
        s_val = str(val).strip()
        if f.field_type in ("TEXT", "EMAIL"):
            if f.min_length is not None and len(s_val) < f.min_length:
                errors.append(f"{f.field_label} must be at least {f.min_length} characters.")
            if f.max_length is not None and len(s_val) > f.max_length:
                errors.append(f"{f.field_label} must not exceed {f.max_length} characters.")
        if f.field_type == "NUMBER":
            try:
                num = float(s_val)
                if f.min_value is not None and num < f.min_value:
                    errors.append(f"{f.field_label} must be >= {f.min_value}.")
                if f.max_value is not None and num > f.max_value:
                    errors.append(f"{f.field_label} must be <= {f.max_value}.")
            except ValueError:
                errors.append(f"{f.field_label} must be a valid number.")
        if f.regex_pattern:
            if not re.search(f.regex_pattern, s_val):
                errors.append(f"{f.field_label} format is invalid.")
    return errors
```

---

## 4. Universal Dynamic Field Input & `CustomResponseDisplay.tsx` (React)

```tsx
// Renders any admin-created CustomFormField inside a wizard section
export function DynamicCustomFieldInput({
  field,
  value,
  disabled,
  onChange,
  onFileUpload,
}: {
  field: {
    field_code: string
    field_label: string
    field_type: string
    is_required: boolean
    options?: string[]
    placeholder?: string
    helper_text?: string
    min_length?: number
    max_length?: number
    min_value?: number
    max_value?: number
    regex_pattern?: string
  }
  value: any
  disabled?: boolean
  onChange: (val: any) => void
  onFileUpload?: (file: File) => Promise<string>
}) {
  const baseCls =
    'mwg-validated-field w-full px-3 py-2.5 rounded-xl border border-slate-200 bg-white text-slate-900 focus:border-indigo-500 focus:outline-none disabled:bg-slate-50'

  return (
    <div className="mwg-field-card p-3.5 rounded-xl border border-slate-200 bg-white space-y-1.5">
      <label className="block text-xs font-bold text-slate-700">
        {field.field_label} {field.is_required && <span className="text-rose-600">*</span>}
      </label>

      {field.field_type === 'DROPDOWN' ? (
        <select value={value || ''} disabled={disabled} required={field.is_required} onChange={(e) => onChange(e.target.value)} className={baseCls}>
          <option value="">Select {field.field_label}</option>
          {(field.options || []).map((opt) => (
            <option key={opt} value={opt}>{opt}</option>
          ))}
        </select>
      ) : field.field_type === 'RADIO' ? (
        <div className="flex flex-wrap gap-2.5 pt-1">
          {(field.options || []).map((opt) => (
            <label key={opt} className="mwg-choice-card px-3 py-2 flex items-center gap-2 text-xs font-semibold cursor-pointer">
              <input type="radio" name={field.field_code} value={opt} checked={value === opt} disabled={disabled} required={field.is_required} onChange={() => onChange(opt)} />
              <span>{opt}</span>
            </label>
          ))}
        </div>
      ) : field.field_type === 'CHECKBOX' ? (
        <div className="flex flex-wrap gap-2.5 pt-1">
          {(field.options && field.options.length > 0 ? field.options : ['Yes']).map((opt) => {
            const arr = Array.isArray(value) ? value : value ? [value] : []
            const checked = arr.includes(opt)
            return (
              <label key={opt} className="mwg-choice-card px-3 py-2 flex items-center gap-2 text-xs font-semibold cursor-pointer">
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={disabled}
                  onChange={(e) => onChange(e.target.checked ? [...arr, opt] : arr.filter((x: string) => x !== opt))}
                />
                <span>{opt}</span>
              </label>
            )
          })}
        </div>
      ) : field.field_type === 'FILE_UPLOAD' ? (
        <input
          type="file"
          disabled={disabled}
          className="mwg-file-input w-full text-xs text-slate-600"
          onChange={async (e) => {
            const file = e.target.files?.[0]
            if (file && onFileUpload) {
              const uploadedUrl = await onFileUpload(file)
              onChange(uploadedUrl)
            }
          }}
        />
      ) : (
        <input
          type={field.field_type === 'NUMBER' ? 'number' : field.field_type === 'DATE' ? 'date' : field.field_type === 'EMAIL' ? 'email' : 'text'}
          value={value ?? ''}
          disabled={disabled}
          required={field.is_required}
          placeholder={field.placeholder || ''}
          minLength={field.min_length}
          maxLength={field.max_length}
          min={field.min_value}
          max={field.max_value}
          pattern={field.regex_pattern || undefined}
          onChange={(e) => onChange(e.target.value)}
          className={baseCls}
        />
      )}

      {field.helper_text && <p className="text-xs text-slate-500">{field.helper_text}</p>}
    </div>
  )
}
```
