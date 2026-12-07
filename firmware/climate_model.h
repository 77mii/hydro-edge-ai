#pragma once
#include <cstdarg>
namespace Eloquent {
    namespace ML {
        namespace Port {
            class ClimateTree {
                public:
                    /**
                    * Predict class for features vector
                    */
                    int predict(float *x) {
                        if (x[1] <= -9.270000219345093) {
                            if (x[0] <= 2.009999990463257) {
                                return 2;
                            }

                            else {
                                return 1;
                            }
                        }

                        else {
                            if (x[1] <= 10.065000057220459) {
                                return 0;
                            }

                            else {
                                return 1;
                            }
                        }
                    }

                protected:
                };
            }
        }
    }