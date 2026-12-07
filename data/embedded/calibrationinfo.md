## Calibration Data Summary

## PH SENSOR

These values come from your final settled calibration run $N = 20$ samples, 20% trim ($k = 4$, averaging middle 12) voltage divider ($2 \times 4.7\text{k}\Omega$ metal film resistors) into the ESP32 ADC (12-bit, `ADC_11db`):

| Standard Buffer | Filtered ADC Voltage ($V_{\text{ADC}}$) | Post-Calibration Reading | Residual Error ($\Delta\text{pH}$) |
| --- | --- | --- | --- |
| **pH 4.01** | `1.771 V` | `4.06 pH` | `+0.05 pH` |
| **pH 6.86** | `1.543 V` | `6.90 pH` | `+0.04 pH` |
| **pH 9.18** | *Not measured* | *Not measured* | *N/A* |

*Note: Before the hardware settled and the trimmed-mean filter was applied, your earlier preliminary run logged `1.558 V` at pH 6.86 and `1.765 V` (`1.764–1.766 V`) at pH 4.01, yielding a temporary fit of $m = -13.768, b = 28.311$. The pre-divider `Po` baseline at pH 6.86 bottomed out at `3.09 V`.*

---

## Fitted Linear Equation and $R^2$

Using $y = \text{pH}$ and $x = V_{\text{ADC}}$ (post-divider voltage in Volts):

$$y = -12.500x + 26.148$$

* **Slope ($m$):** $-12.500\text{ pH/V}$ (exact from $\frac{4.01 - 6.86}{1.771 - 1.543}$)
* **Intercept ($b$):** $26.1475$ (rounded to `26.148` in firmware)
* **Coefficient of Determination ($R^2$):** **Not statistically valid ($1.000$ by definition).** A linear equation fitted to only two points has zero degrees of freedom and always produces $R^2 = 1.000$. For formal documentation, report this as a **two-point linear calibration** without an $R^2$ claim—or measure the **pH 9.18** buffer (and/or replicate trials) to compute a genuine OLS $R^2$.

---

## Post-Calibration Residual Error

* **Range:** $+0.04\text{ to }+0.05\text{ pH}$ (within **$\pm 0.05\text{ pH}$**)
* **Mean Absolute Error (MAE):** $0.045\text{ pH}$
* **Root Mean Square Error (RMSE):** $0.045\text{ pH}$

This is with signal isolator

## TDS Sensor

 single-point calibration at $25.0^\circ\text{C}$ ($V = 1.835\text{ V}$, $k = 0.9198$), independent post-calibration verification in fresh $1413\ \mu\text{S/cm}$ standard solution yielded $1418 \pm 4\ \mu\text{S/cm}$ ($709.0 \pm 2.0\text{ ppm}$ at a $0.5$ TDS conversion factor), corresponding to a mean residual error of $+5\ \mu\text{S/cm}$ ($+0.35\%$) and a coefficient of variation of $0.28\%$.