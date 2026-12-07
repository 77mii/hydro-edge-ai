#pragma once
#include <cstdarg>
namespace Eloquent {
    namespace ML {
        namespace Port {
            class NutrientTree {
                public:
                    /**
                    * Predict class for features vector
                    */
                    int predict(float *x) {
                        if (x[2] <= 0.5049999803304672) {
                            if (x[1] <= 228.8000030517578) {
                                if (x[1] <= -199.8000030517578) {
                                    if (x[0] <= 2.062000036239624) {
                                        return 1;
                                    }

                                    else {
                                        return 0;
                                    }
                                }

                                else {
                                    return 0;
                                }
                            }

                            else {
                                return 3;
                            }
                        }

                        else {
                            if (x[1] <= 242.79999542236328) {
                                return 2;
                            }

                            else {
                                return 3;
                            }
                        }
                    }

                protected:
                };
            }
        }
    }