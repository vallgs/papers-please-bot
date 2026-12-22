import platform
from abc    import ABC
from PIL    import Image
from typing import Self, Type, ClassVar, Callable, TypeVar, Generic, TYPE_CHECKING
import numpy as np, pyautogui as pg

from modules.utils import bgFilter, offsetBox

if TYPE_CHECKING:
    from tas import TAS

T = TypeVar("T")
class TypedGetterProperty(property, Generic[T]):
    def __get__(self, instance, owner: Type | None = None) -> T:
        return super().__get__(instance, owner)

class BaseDocument(ABC):
    TAS: ClassVar[Type["TAS"]] = None # again, circular imports (ugh)

    LAYOUT: dict[str, tuple[int, int, int, int]] = None

    @staticmethod
    def load(): 
        raise NotImplementedError
    
    @staticmethod
    def checkMatch(docImg: Image.Image) -> bool: 
        raise NotImplementedError
    
    @staticmethod
    def getBgs(layout: dict[str, tuple[int, int, int, int]], innerTexture: Image.Image) -> dict[str, Image.Image]:
        return {key: innerTexture.crop(box) for key, box in layout.items()}
    
    @staticmethod
    def __sealFilter(sealArea: np.ndarray, background: Image.Image, whiteBg: Image.Image) -> np.ndarray:
        if platform.system() == "Darwin":
            # 1.4 : couleurs décalées de quelques unités ; fond reconnu à 4 près
            diff = sealArea.copy()
            diff[(np.abs(sealArea.astype(int) - np.asarray(background).astype(int)[..., :sealArea.shape[-1]]) <= 4).all(axis = -1)] = [0, 0, 0]
        else:
            diff = bgFilter(np.asarray(background), sealArea)
    
        if whiteBg is None:
            whiteBg = background.copy()
            whiteBg.paste((255, 255, 255), (0, 0) + whiteBg.size)

        np.copyto(diff, whiteBg, where = diff != 0)
        return diff
    
    @staticmethod
    def checkNoSeal(sealArea: np.ndarray, background: Image.Image, seal: Image.Image, whiteBg: Image.Image | None = None) -> bool:
        filtered = Image.fromarray(BaseDocument.__sealFilter(sealArea, background, whiteBg))
        if platform.system() == "Darwin":
            return pg.locate(seal, filtered, confidence = 0.8) is None
        return pg.locate(seal, filtered) is None
    
    @staticmethod
    def sealPos(sealArea: np.ndarray, background: Image.Image, whiteBg: Image.Image | None = None) -> tuple[int, int]:
        ys, xs, _ = BaseDocument.__sealFilter(sealArea, background, whiteBg).nonzero()
        return (xs[0], ys[0])

    @staticmethod
    def field(fn: Callable[[Self], T]) -> TypedGetterProperty[T]:
        @TypedGetterProperty
        def wrapper(self):
            fieldName = "_cached__" + fn.__name__
            
            if hasattr(self, fieldName):
                val = getattr(self, fieldName)
            else:
                val = fn(self)
                setattr(self, fieldName, val)
            return val
        return wrapper
    
    def __init__(self, docImg: Image.Image, tableOffs: tuple[int, int]):
        self.docImg      = docImg
        self.__tableOffs = tableOffs

    def getTableBox(self, field: str):
        if self.LAYOUT is None and hasattr(self, "type_") and hasattr(getattr(self, "type_"), "layout"): # for passport class
            return offsetBox(getattr(self.type_.layout, field), self.__tableOffs)
        else:
            return offsetBox(self.LAYOUT[field], self.__tableOffs)            

class Document(BaseDocument): ...