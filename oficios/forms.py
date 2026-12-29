from django import forms
from django.utils import timezone
from .models import (
    Oficio, OficioMPA, OficioJudicial, Nota, Institucion, Caratula, Juzgado, CategoriaJuzgado, CaratulaOficio
)


class OficioForm(forms.ModelForm):
    PLAZO_UNIDAD_CHOICES = (
        ('horas', 'Horas'),
        ('dias', 'Dias'),
    )
    plazo_unidad = forms.ChoiceField(
        choices=PLAZO_UNIDAD_CHOICES,
        required=False,
        label='Unidad de plazo',
        widget=forms.Select(attrs={'class': 'form-control'})
    )
    instituciones = forms.ModelMultipleChoiceField(
        queryset=Institucion.objects.all().order_by('nombre'),
        required=False,
        label='Instituciones',
        widget=forms.SelectMultiple(attrs={'class': 'form-control'})
    )

    class Meta:
        model = Oficio
        fields = [
            'nro_oficio', 'numero_interno', 'denuncia', 'legajo', 'juzgado',
            'plazo_horas', 'fecha_emision', 'fecha_vencimiento', 'caratula',
            'caratula_oficio', 'archivo_pdf', 'caso',
            'instituciones'
        ]
        widgets = {
            'fecha_emision': forms.DateTimeInput(
                attrs={'type': 'datetime-local', 'placeholder': 'YYYY-MM-DD HH:MM'},
                format='%Y-%m-%dT%H:%M'
            ),
            'fecha_vencimiento': forms.DateTimeInput(
                attrs={'type': 'datetime-local', 'placeholder': 'YYYY-MM-DD HH:MM'},
                format='%Y-%m-%dT%H:%M'
            ),
            'nro_oficio': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: 1234/2025'}),
            'denuncia': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Denuncia 5678'}),
            'legajo': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Legajo 9012'}),
            'plazo_horas': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Horas de plazo (opcional)'}),
            'juzgado': forms.Select(attrs={'class': 'form-control'}),
            'archivo_pdf': forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,.zip,.rar'}),
            'caso': forms.HiddenInput(),
        }
        labels = {
            'juzgado': 'Agente emisor',
            'archivo_pdf': 'Archivo adjunto',
            'nro_oficio': 'Numero de Oficio',
            'caratula_oficio': 'Caratula de Documento'
        }
        help_texts = {
            'archivo_pdf': 'Sube el archivo PDF, ZIP o RAR del oficio. Tamaño máximo: 10MB.',
        }

    def clean_archivo_pdf(self):
        archivo = self.cleaned_data.get('archivo_pdf', False)
        if archivo:
            if archivo.size > 10 * 1024 * 1024:  # 10MB
                raise forms.ValidationError("El archivo es demasiado grande. El tamano maximo permitido es 10MB.")
            allowed_extensions = ['.pdf', '.zip', '.rar']
            if not any(archivo.name.lower().endswith(ext) for ext in allowed_extensions):
                raise forms.ValidationError("Solo se permiten archivos PDF, ZIP o RAR.")
        return archivo

    def juzgados_categorias_map(self):
        if 'juzgado' not in self.fields:
            return {}
        return {
            str(juzgado.pk): (juzgado.id_categoria.nombre if juzgado.id_categoria else '')
            for juzgado in self.fields['juzgado'].queryset
        }

    def categorias_juzgado(self):
        return CategoriaJuzgado.objects.all().order_by('nombre')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Set initial fecha_emision to now if not set
        if not self.instance.pk:
            local_now = timezone.localtime(timezone.now())
            self.initial['fecha_emision'] = local_now.strftime('%Y-%m-%dT%H:%M')
        self.initial.setdefault('plazo_unidad', 'dias')
        self.initial.setdefault('plazo_horas', 5)
        if self.instance.pk and self.instance.fecha_vencimiento:
            local_vencimiento = timezone.localtime(self.instance.fecha_vencimiento)
            self.initial['fecha_vencimiento'] = local_vencimiento.strftime('%Y-%m-%dT%H:%M')

        # Configurar campos opcionales
        for field_name in (
            'nro_oficio', 'numero_interno', 'denuncia', 'legajo', 'expediente', 'juzgado',
            'plazo_horas', 'plazo_unidad', 'fecha_vencimiento', 'caratula',
            'caratula_oficio', 'archivo_pdf'
        ):
            if field_name in self.fields:
                self.fields[field_name].required = False
        if (
            (self.is_bound and self.data.get('fecha_vencimiento'))
            or (self.instance.pk and self.instance.fecha_vencimiento)
        ):
            self.fields['fecha_vencimiento'].widget.attrs['data-manual'] = 'true'

        # Quitar ayudas en campos con placeholder para evitar redundancia
        for field_name in ('denuncia', 'legajo'):
            if field_name in self.fields:
                self.fields[field_name].help_text = ''

        # Placeholders y labels vacios para selects opcionales
        if 'juzgado' in self.fields:
            self.fields['juzgado'].queryset = Juzgado.objects.select_related('id_categoria').order_by('nombre')
            self.fields['juzgado'].empty_label = 'Seleccione agente emisor (opcional)'
        if 'caratula' in self.fields:
            self.fields['caratula'].empty_label = 'Seleccione caratula (opcional)'

        if 'caratula_oficio' in self.fields:
            self.fields['caratula_oficio'].widget.attrs.setdefault(
                'placeholder',
                'Ej: Caratula del oficio'
            )

        # Agregar clases de Bootstrap a todos los campos (evitar checkbox)
        from django.forms import CheckboxInput
        for field_name, field in self.fields.items():
            if field_name == 'fecha_emision':  # Ya esta manejado
                continue
            if isinstance(field.widget, CheckboxInput):
                continue
            existing = field.widget.attrs.get('class', '')
            field.widget.attrs['class'] = (existing + ' form-control').strip()

    def clean(self):
        cleaned = super().clean()
        # No exigir instituciones: permitir crear sin institucion
        plazo_horas = cleaned.get('plazo_horas')
        plazo_unidad = cleaned.get('plazo_unidad') or 'horas'
        if plazo_horas and plazo_unidad == 'dias':
            cleaned['plazo_horas'] = plazo_horas * 24
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance._plazo_unidad = self.cleaned_data.get('plazo_unidad') or 'horas'
        instance._fecha_vencimiento_manual = self.cleaned_data.get('fecha_vencimiento')
        if commit:
            instance.save()
            self.save_m2m()
        return instance


def configurar_mpa(form):
    """Presentación común al alta y a la edición del oficio MPA."""
    form.es_mpa = True
    for nombre, etiqueta in {
        'nro_oficio': 'Número de oficio MPA',
        'denuncia': 'Número de denuncia',
        'legajo': 'Número de legajo',
        'caratula_oficio': 'Carátula del documento',
    }.items():
        form.fields[nombre].label = etiqueta
    form.fields['nro_oficio'].required = True
    form.fields['nro_oficio'].help_text = 'Ejemplo: 401/25'
    form.fields['legajo'].help_text = 'Ejemplo: P-28547/2025'
    form.fields['numero_interno'].help_text = ''
    form.fields['caratula_oficio'].widget.attrs['placeholder'] = 'Escriba la carátula del oficio'
    form.fields['archivo_pdf'].help_text = 'PDF, ZIP o RAR de hasta 10 MB.'


class OficioUpdateForm(OficioForm):
    class Meta(OficioForm.Meta):
        fields = [field for field in OficioForm.Meta.fields if field not in ('instituciones', 'caso')] + ['institucion']
        widgets = {
            **OficioForm.Meta.widgets,
            'institucion': forms.Select(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields.pop('instituciones', None)
        self.fields['institucion'].queryset = Institucion.objects.order_by('nombre')
        self.fields['institucion'].empty_label = 'Sin institución'
        if self.instance.tipo_documento == Oficio.TIPO_DOCUMENTO_MPA:
            configurar_mpa(self)


class OficioMPAForm(OficioForm):
    class Meta(OficioForm.Meta):
        model = OficioMPA
        fields = [
            'nro_oficio', 'numero_interno', 'denuncia', 'legajo', 'juzgado',
            'plazo_horas', 'fecha_emision', 'fecha_vencimiento', 'caratula',
            'caratula_oficio', 'archivo_pdf', 'caso',
            'instituciones'
        ]
        widgets = {
            **OficioForm.Meta.widgets,
            'nro_oficio': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: 401/25'}),
            'denuncia': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: 12345'}),
            'legajo': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: P-28547/2025'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        configurar_mpa(self)


class OficioJudicialForm(OficioForm):
    class Meta(OficioForm.Meta):
        model = OficioJudicial
        fields = [
            'nro_oficio', 'numero_interno', 'expediente', 'juzgado',
            'plazo_horas', 'fecha_emision', 'fecha_vencimiento', 'caratula',
            'caratula_oficio', 'archivo_pdf', 'caso',
            'instituciones'
        ]
        widgets = {
            **OficioForm.Meta.widgets,
            'nro_oficio': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: 1864007'}),
            'expediente': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: X-244216/2024 o VJ-16791/2026'}),
        }
        labels = {
            **OficioForm.Meta.labels,
            'nro_oficio': 'Numero de Oficio Judicial',
            'expediente': 'Numero de Expediente',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['expediente'].required = True
        self.fields['nro_oficio'].help_text = 'Formato: 1864007'
        self.fields['expediente'].help_text = 'Formato: X-244216/2024 o VJ-16791/2026'


class NotaForm(OficioForm):
    class Meta(OficioForm.Meta):
        model = Nota
        fields = [
            'nro_oficio', 'numero_interno', 'juzgado',
            'plazo_horas', 'fecha_emision', 'fecha_vencimiento', 'caratula',
            'caratula_oficio', 'archivo_pdf', 'caso',
            'instituciones'
        ]
        widgets = {
            **OficioForm.Meta.widgets,
            'nro_oficio': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Nota 12/2026'}),
        }
        labels = {
            **OficioForm.Meta.labels,
            'nro_oficio': 'Numero de Nota',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['nro_oficio'].required = False
        self.fields['nro_oficio'].help_text = 'Opcional. Completar solo si la nota tiene numero.'
