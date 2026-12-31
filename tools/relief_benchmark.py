"""用已知起伏、带噪声的合成剖面测试低起伏累计量。仅检验数值算法。"""
import numpy as np
from climbs import analyze


def trials(wavelength,noise):
    x = np.arange(0,10001,25)
    ground = 10*np.sin(2*np.pi*x/wavelength) if wavelength else np.zeros(len(x))
    expected = np.maximum(0,np.diff(ground)).sum()
    errors = []
    wide = 0
    for seed in range(100):
        z = ground+np.random.default_rng(seed).normal(0,noise,len(x))
        stats = {}
        _,up,_,_ = analyze(x,z,diagnostics=stats)
        # 此处比较报告中整数米值。基准与候选采用相同的舍入。
        estimate = np.rint(up[0])
        errors.append([stats['baseline_ascent_m']-expected,estimate-expected])
        wide += stats['filter_points']==11
    delta = np.abs(errors)
    return dict(truth_m=round(float(expected),1),wide=wide,
                mae_m=np.mean(delta,axis=0).round(1).tolist(),
                within=np.sum(delta<=max(30,.1*expected),axis=0).tolist())


if __name__=='__main__':
    for noise in (1,2):
        for wavelength in (0,250,500,1000,2000):
            print('噪声标准差',noise,'米，周期',wavelength,'米',trials(wavelength,noise))
